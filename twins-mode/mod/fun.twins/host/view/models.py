"""Read a whole pair into QImages off the GUI thread and publish it as one unit."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..preferences import DEMO, read_local
from .spine import locate
from .spine.player import SpineModel

RESOURCES = Path(__file__).resolve().parents[2] / "resources"
BUNDLED = ("栗团", "月芽")
ALIASES = {
    "idle": ("idle",),
    "walk": ("move",),
    "run": ("move",),
    "look": ("reply", "click"),
    "invite": ("greet", "click"),
    "brake": ("random", "reply"),
    "jump": ("cheer", "click", "move"),
    "flip": ("cheer", "click", "move"),
    "pivot": ("idle",),
    "beckon": ("greet", "idle"),
    "track": ("reply", "greet"),
    "slide": ("sit", "random", "move"),
    "tag": ("click", "cheer"),
    "click": ("click", "greet"),
    "drag": ("drag",),
    "sit": ("sit", "sleep"),
    "sleep": ("sleep", "sit"),
    "wave": ("greet", "click"),
    "echo": ("reply", "click"),
    "cheer": ("cheer", "click"),
    "stretch": ("random", "reply"),
    "offer": ("greet", "click"),
    "indicate": ("greet", "click"),
    "taste": ("click", "reply"),
    "bite": ("reply", "click"),
    "listen": ("reply", "click"),
    "attend": ("reply", "click"),
    "murmur": ("greet", "click"),
    "sky": ("cheer", "greet", "reply"),
    "yawn": ("random", "reply"),
}


class Role:
    def __init__(self, folder, directory, demo=None):
        self.name = folder.name
        self.small = demo is not None
        self.model = model = SpineModel(directory, demo=demo)
        duet = model.export.manifest.get("duet")
        duet = duet if isinstance(duet, dict) else {}
        self.role = duet.get("role", "")
        mapping = duet.get("clips")
        mapping = mapping if isinstance(mapping, dict) else {}
        self.actions = {}
        self.dedicated = all(
            isinstance(mapping.get(k), str) and mapping[k] in model.clips
            for k in ("walk", "run", "jump", "slide", "track", "offer", "listen", "sky", "yawn")
        )
        for key, fallbacks in ALIASES.items():
            requested = mapping.get(key) or (mapping.get("jump") if key == "flip" else None)
            if isinstance(requested, str) and requested in model.clips:
                self.actions[key] = requested
            else:
                self.actions[key] = next(
                    (model.groups[k][0] for k in fallbacks if model.groups.get(k)), model.idle
                )
        self.portrait = model.renderer.frame(model.idle, 0)

    def clip(self, action):
        return self.model.clips[self.actions[action]]

    def duration(self, action):
        return self.clip(action).duration


@dataclass
class Pair:
    actors: tuple[Role, Role]
    source: str
    positions: list
    warning: str = ""


def _load(source):
    if source == DEMO:
        packaged = RESOURCES / "pair"
        if not packaged.is_dir():
            return tuple(Role(RESOURCES / n, RESOURCES / n, i) for i, n in enumerate(BUNDLED))
        source = str(packaged.resolve())
    if not isinstance(source, str) or not Path(source).is_absolute():
        raise ValueError("请选择包含两个角色文件夹的本地目录")
    parent = Path(source).resolve(strict=True)
    candidates = []
    for folder in parent.iterdir():
        if not folder.is_dir() or folder.name.startswith("."):
            continue
        path = locate(folder)
        if path is not None:
            if not path.resolve().is_relative_to(parent):
                raise ValueError("角色目录必须位于选择的文件夹内")
            candidates.append((folder, path))
    if len(candidates) != 2:
        raise ValueError(f"找到 {len(candidates)} 套模型，请选择正好包含两套 Spine 3.8 模型的目录")
    roles = [Role(*pair) for pair in sorted(candidates)]
    if {r.role for r in roles} == {"instigator", "partner"}:
        roles.sort(key=lambda r: r.role != "instigator")
    return tuple(roles)


def load_pair(source, storage):
    initial = source is None
    saved = {}
    if initial:
        try:
            saved = read_local(storage)
        except OSError:
            saved = {}
        source = saved.get("source")
        if not isinstance(source, str) or not source:
            source = DEMO
    try:
        actors = _load(source)
    except Exception:
        if not initial or source == DEMO:
            raise
        return Pair(_load(DEMO), DEMO, [], "原目录无法读取，已临时使用内置搭档。可重新选择本地目录。")
    positions = saved.get("positions", [])
    if not isinstance(positions, list) or len(positions) != 2:
        positions = []
    return Pair(actors, source, positions)
