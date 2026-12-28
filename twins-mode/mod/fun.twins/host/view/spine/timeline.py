"""Compile the interchangeable JSON / binary tracks into time samples."""

from __future__ import annotations

import math
from bisect import bisect_right


def rgba(value):
    if isinstance(value, str) and len(value) in (6, 8):
        channels = bytes.fromhex(value)
        return tuple(v / 255 for v in channels) + ((1.0,) if len(channels) == 3 else ())
    raise ValueError(f"颜色格式错误：{value}")


def _cubic(t, a, b):
    return 3 * (1 - t) * t * ((1 - t) * a + t * b) + t**3


def _curve(key):
    c = key.get("curve", "linear")
    if isinstance(c, (int, float)):
        c = [c, key.get("c2", 0), key.get("c3", 1), key.get("c4", 1)]
    if isinstance(c, (tuple, list)):
        x1, y1, x2, y2 = c
        # Ten segments match the curve resolution of the 3.8 renderer.
        points = [(_cubic(i / 10, x1, x2), _cubic(i / 10, y1, y2)) for i in range(11)]
        return tuple(zip(*points))
    return c


def _weight(x, curve):
    if curve == "stepped":
        return 0.0
    if not isinstance(curve, tuple):
        return x
    xx, yy = curve
    i = min(len(xx) - 1, max(1, bisect_right(xx, x)))
    return yy[i - 1] + (yy[i] - yy[i - 1]) * ((x - xx[i - 1]) / max(1e-8, xx[i] - xx[i - 1]))


def _values(kind, key):
    if kind == "rotate":
        return (key.get("angle", 0),)
    if kind in ("position", "spacing"):
        return (key.get(kind, 0),)
    if kind == "mix":
        return key.get("rotateMix", 1), key.get("translateMix", 1)
    if kind in ("translate", "shear", "scale"):
        default = 1 if kind == "scale" else 0
        return key.get("x", default), key.get("y", default)
    if kind == "color":
        return rgba(key["color"])
    if kind == "twoColor":
        return rgba(key["light"]) + rgba(key["dark"])[:3]
    if kind == "attachment":
        return key.get("name")
    if kind == "order":
        return key.get("offsets", [])
    if kind == "ik":
        return (
            key.get("mix", 1),
            key.get("softness", 0),
            key.get("bendPositive", True),
            key.get("compress", False),
            key.get("stretch", False),
        )
    if kind == "transform":
        return tuple(key.get(k, 1) for k in ("rotateMix", "translateMix", "scaleMix", "shearMix"))
    if kind == "deform":
        offset = int(key.get("offset", 0))
        values = key.get("vertices", [])
        if offset < 0 or offset + len(values) > 400_000:
            raise ValueError("网格变形数据超出范围")
        return {i: v for i, v in enumerate(values, offset) if v}
    raise ValueError(f"不支持的时间轴：{kind}")


class Track:
    def __init__(self, kind, frames):
        self.kind = kind
        self.times = [float(f.get("time", 0)) for f in frames]
        if not self.times or not all(math.isfinite(t) and 0 <= t <= 3600 for t in self.times):
            raise ValueError("空时间轴或帧时间错误")
        if self.times != sorted(self.times):
            raise ValueError("关键帧必须按时间排序")
        self.values = [_values(kind, f) for f in frames]
        self.curves = [_curve(f) for f in frames]

    def sample(self, time, default=None):
        i = bisect_right(self.times, time) - 1
        if i < 0:
            return default
        value = self.values[i]
        if i == len(self.times) - 1 or self.kind in ("attachment", "order"):
            return value
        fraction = (time - self.times[i]) / max(1e-9, self.times[i + 1] - self.times[i])
        factor = _weight(fraction, self.curves[i])
        other = self.values[i + 1]
        if self.kind == "deform":
            return {
                k: (1 - factor) * value.get(k, 0) + factor * other.get(k, 0)
                for k in value.keys() | other.keys()
            }
        if self.kind == "rotate":
            delta = other[0] - value[0]
            if abs(delta) > 180:
                delta = (delta + 180) % 360 - 180
            return (value[0] + factor * delta,)
        return tuple(a if isinstance(a, bool) else a + factor * (b - a) for a, b in zip(value, other))


class ClipData:
    def __init__(self, anim, skin_names):
        self.duration = max((float(e.get("time", 0)) for e in anim.get("events", [])), default=0.0)
        self.bones = self.channels(anim.get("bones", {}))
        self.slots = self.channels(anim.get("slots", {}))
        self.paths = self.channels(anim.get("paths") or anim.get("path", {}))
        self.constraints = {
            (kind, name): self.track(kind, frames)
            for kind in ("ik", "transform")
            for name, frames in anim.get(kind, {}).items()
            if frames
        }
        self.deforms = {}
        for skin in skin_names:
            for slot, shapes in anim.get("deform", {}).get(skin, {}).items():
                for name, frames in shapes.items():
                    if frames:
                        self.deforms[slot, name] = self.track("deform", frames)
        frames = anim.get("drawOrder") or anim.get("draworder")
        self.order = self.track("order", frames) if frames else None
        if self.duration < 0.04:
            self.duration = 2.0

    def track(self, kind, frames):
        track = Track(kind, frames)
        self.duration = max(self.duration, track.times[-1])
        return track

    def channels(self, groups):
        return {
            name: {kind: self.track(kind, frames) for kind, frames in group.items() if frames}
            for name, group in groups.items()
        }
