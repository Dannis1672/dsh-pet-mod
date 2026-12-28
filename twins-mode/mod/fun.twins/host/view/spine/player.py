"""Frame cache. Decode using QImage in the worker. Create masks only during GUI playback."""

from __future__ import annotations

import re
from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QBitmap, QImage, QPainter, QRegion

from ..ground import STANDING
from .duet_profile import apply_profile
from .files import Export
from .render import Renderer

# Keep generic poses, combat clips and partner-only actions out of random play.
_GROUPS = {
    "idle": ("idle", "baseidle", "relax", "stand", "idleloop", "待机", "呼吸"),
    "move": ("walk", "walking", "run", "move", "moveloop", "行走", "走路"),
    "turn": ("turn", "turnaround", "转身", "转向"),
    "click": ("click", "touch", "interact", "tap", "trusttap", "trust", "点触", "摸头"),
    "drag": ("drag", "carry", "pickedup", "suspend", "悬空", "拖拽"),
    "sit": ("sit", "sitting", "坐下", "坐姿"),
    "sleep": ("sleep", "sleeping", "睡觉", "睡眠"),
    "greet": ("greet", "wave", "hello", "招手"),
    "reply": ("reply", "nod", "回应", "点头"),
    "cheer": ("cheer", "highfive", "击掌", "欢呼"),
    "random": ("relaxidle", "special", "stretch", "yawn", "休闲", "伸懒腰"),
}


def classify(names, manifest):
    groups = {key: [] for key in _GROUPS}
    normalized = {}
    for name in names:
        tag = re.sub(r"[\s_.-]+|\d+$", "", name.casefold())
        normalized.setdefault(tag, []).append(name)
    for group, words in _GROUPS.items():
        for word in words:
            groups[group].extend(normalized.get(word, ()))
    actions = manifest.get("actions", {})
    if not isinstance(actions, dict):
        raise TypeError("动作映射 actions 应为对象")
    for key, value in actions.items():
        if key not in groups:
            raise ValueError(f"未知的动作类别：{key}")
        selected = [value] if isinstance(value, str) else list(value)
        if any(item not in names for item in selected):
            raise ValueError(f"动作映射 {key} 中有不存在的动作")
        groups[key] = selected
    if not groups["idle"]:
        groups["idle"] = [normalized.get("default", names)[0]]
    idle = groups["idle"][0]
    for key in ("random", "move", "turn"):
        groups[key] = [n for n in groups[key] if n != idle]
    groups["other"] = [n for n in names if not any(n in group for group in groups.values())]
    return groups


class SpineModel:
    def __init__(self, path: Path, *, demo=None):
        self.export = Export(path)
        if demo is not None:
            from ..demo import prepare_demo

            prepare_demo(self.export, demo)
        else:
            apply_profile(self.export)
        additions = self.export.settings.get("motions", {})
        if not isinstance(additions, dict):
            raise TypeError("motions 应为动作名到叠加动作的映射")
        names = [*self.export.data["animations"], *additions]
        if any(not isinstance(name, str) or not name for name in names):
            raise ValueError("动画名称不能为空")
        self.groups = classify(names, self.export.manifest)
        self.idle = self.groups["idle"][0]
        self.renderer = Renderer(self.export, self.idle, self.groups["sit"] + self.groups["sleep"])
        self.clips = self.renderer.clips
        if demo is not None:
            from ..demo import SmallSteps

            names = self.export.manifest["duet"]["clips"]
            for key in ("walk", "run"):
                self.clips[names[key]].gait = SmallSteps(key == "run", demo == 1)
            self.clips[names["jump"]].airborne = True
        self.fps = min(60, max(10, int(self.export.settings.get("fps", 30))))
        self.stride = min(240, max(10, float(self.export.settings.get("stride", 96))))
        self.distances = {
            name: clip.gait.stride * self.renderer.scale
            for name, clip in self.clips.items()
            if getattr(clip, "gait", None)
        }
        if self.groups["move"]:
            self.stride = self.distances.get(self.groups["move"][0], self.stride)
        self._images = OrderedDict()
        self._image_bytes = 0
        self.cache_limit = 32 * 1024 * 1024
        # Fail before replacing an existing window or committing an import.
        # Validate every motion in a local profile before replacing the previous pair.
        if len(self.clips) > 160:
            raise ValueError("单只动作数量超出范围")
        for name, clip in self.clips.items():
            self.renderer.frame(name, 0)
            self.renderer.frame(name, clip.duration * 0.5)

    def frame(self, name, index, seconds, effort=1.0, rest=None):
        """Keep recently rendered pixels only. Large transparent margins cost no cache space."""
        if rest is not None:
            return self.renderer.frame(name, seconds, effort, rest)
        if effort != 1.0 and effort is not STANDING:
            return self.renderer.frame(name, seconds, effort)
        key = (
            name,
            index,
            effort is STANDING,
            getattr(self.clips[name], "offer_height", None),
            getattr(self.clips[name], "ear_clearance", 0),
        )
        cached = self._images.get(key)
        if cached is not None:
            self._images.move_to_end(key)
            size, point, crop = cached
            image = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(0)
            with QPainter(image) as painter:
                painter.drawImage(point, crop)
            return image
        image = self.renderer.frame(name, seconds, effort)
        if not self.cache_limit:
            return image
        # QBitmap treats black as set. Matching transparent pixels become white.
        mask = image.createMaskFromColor(0, Qt.MaskMode.MaskInColor)
        rect = QRegion(QBitmap.fromImage(mask)).boundingRect()
        if not rect.isEmpty():
            crop = image.copy(rect)
            self._images[key] = image.size(), rect.topLeft(), crop
            self._image_bytes += crop.sizeInBytes()
            while self._image_bytes > self.cache_limit:
                _, (_, _, old) = self._images.popitem(last=False)
                self._image_bytes -= old.sizeInBytes()
        return image
