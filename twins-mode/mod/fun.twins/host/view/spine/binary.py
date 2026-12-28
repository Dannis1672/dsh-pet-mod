"""Read a local Spine 3.8 skeleton into the same data model as the JSON importer.

Wire format references: https://esotericsoftware.com/spine-binary-format and the
3.8 field layout. No runtime, asset unpacker or audio player is required.
"""

from __future__ import annotations

import math
import struct


class Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0
        self.strings = [None]
        self.bones = []
        self.slots = []
        self.constraints = {}
        self.skins = []
        self.audio_flags = []
        self.extra = False
        self.remaining_items = 2_000_000

    def take(self, size):
        end = self.pos + size
        if size < 0 or end > len(self.data):
            raise ValueError("骨骼文件不完整")
        chunk = self.data[self.pos : end]
        self.pos = end
        return chunk

    def byte(self):
        self.pos += 1
        return self.data[self.pos - 1]

    def flag(self):
        return bool(self.byte())

    def var(self):
        number = 0
        for bits in range(0, 35, 7):
            piece = self.byte()
            number |= (piece & 127) << bits
            if piece < 128:
                if number > 0xFFFFFFFF:
                    break
                return number
        raise ValueError("整数编码无效")

    def count(self, limit=200_000):
        n = self.var()
        self.remaining_items -= n
        if n > limit or self.remaining_items < 0:
            raise ValueError("骨骼文件的项目数过多")
        return n

    def text(self):
        size = self.var()
        return self.take(size - 1).decode("utf-8") if size else None

    def ref(self):
        return self.strings[self.var()]

    def floats(self, count):
        values = struct.unpack(f">{count}f", self.take(4 * count))
        if not all(map(math.isfinite, values)):
            raise ValueError("骨骼数据包含无效浮点数")
        return values

    def number(self):
        return self.floats(1)[0]

    def fields(self, names):
        keys = names.split()
        return dict(zip(keys, self.floats(len(keys))))

    def color(self):
        return self.take(4).hex()

    def name(self, items):
        return items[self.var()]["name"]

    def named(self, items):
        return [self.name(items) for _ in range(self.count())]

    def constraint(self, category):
        spec = {
            "name": self.text(),
            "order": self.var(),
            "skin": self.flag(),
            "bones": self.named(self.bones),
        }
        spec["target"] = self.name(self.slots if category == "path" else self.bones)
        if category == "ik":
            spec.update(self.ik_params())
            spec["uniform"] = self.flag()
        elif category == "transform":
            spec.update(local=self.flag(), relative=self.flag())
            spec.update(
                self.fields("rotation x y scaleX scaleY shearY rotateMix translateMix scaleMix shearMix")
            )
        else:
            spec["positionMode"] = ("fixed", "percent")[self.var()]
            spec["spacingMode"] = ("length", "fixed", "percent")[self.var()]
            spec["rotateMode"] = ("tangent", "chain", "chainScale")[self.var()]
            spec.update(self.fields("rotation position spacing rotateMix translateMix"))
        return spec

    def ik_params(self):
        return {
            "mix": self.number(),
            "softness": self.number(),
            "bendPositive": self.byte() == 1,
            "compress": self.flag(),
            "stretch": self.flag(),
        }

    def vertices(self, count):
        if not self.flag():
            return self.floats(count * 2)
        packed = []
        for _ in range(count):
            influences = self.count(1024)
            packed.append(influences)
            for _ in range(influences):
                packed.extend([self.var(), *self.floats(3)])
        return packed

    def shorts(self):
        n = self.count(400_000)
        return struct.unpack(f">{n}H", self.take(n * 2))

    def attachment(self, key):
        name = self.ref() or key
        kind = ("region", "boundingbox", "mesh", "linkedmesh", "path", "point", "clipping")[self.byte()]
        a = {"name": name, "type": kind}
        if kind in ("region", "mesh", "linkedmesh"):
            a["path"] = self.ref() or name
            if kind == "region":
                a.update(self.fields("rotation x y scaleX scaleY width height"))
            a["color"] = self.color()
            if kind == "mesh":
                n = self.count(65535)
                a["uvs"] = self.floats(n * 2)
                a["triangles"] = self.shorts()
                a["vertices"] = self.vertices(n)
                a["hull"] = self.var()
                if self.extra:
                    self.shorts()
            elif kind == "linkedmesh":
                a.update(skin=self.ref(), parent=self.ref(), deform=self.flag())
            if self.extra and kind != "region":
                a.update(self.fields("width height"))
        else:
            if kind == "point":
                a.update(self.fields("rotation x y"))
            else:
                if kind == "clipping":
                    a["end"] = self.name(self.slots)
                if kind == "path":
                    a.update(closed=self.flag(), constantSpeed=self.flag())
                n = self.count(65535)
                a.update(vertexCount=n, vertices=self.vertices(n))
                if kind == "path":
                    a["lengths"] = self.floats(n // 3)
            if self.extra:
                self.color()
        return a

    def skin(self, default):
        skin = {"name": "default" if default else self.ref(), "attachments": {}}
        if not default:
            skin["bones"] = self.named(self.bones)
            for group, items in self.constraints.items():
                skin[group] = self.named(items)
        slots = self.count()
        if not slots and default:
            return
        for _ in range(slots):
            slot = self.name(self.slots)
            group = skin["attachments"][slot] = {}
            for _ in range(self.count()):
                key = self.ref()
                group[key] = self.attachment(key)
        self.skins.append(skin)

    def track(self, kind):
        count = self.count()
        frames = []
        for i in range(count):
            key = {"time": self.number()}
            if kind == "attachment":
                key["name"] = self.ref()
            elif kind == "deform":
                size = self.count()
                if size:
                    key["offset"] = self.count()
                    key["vertices"] = self.floats(size)
            elif kind == "ik":
                key.update(self.ik_params())
            elif kind == "color":
                key["color"] = self.color()
            elif kind == "twoColor":
                key.update(light=self.color(), dark=self.color()[2:])
            else:
                names = {
                    "rotate": "angle",
                    "transform": "rotateMix translateMix scaleMix shearMix",
                    "position": "position",
                    "spacing": "spacing",
                    "mix": "rotateMix translateMix",
                }
                key.update(self.fields(names.get(kind, "x y")))
            if kind != "attachment" and i + 1 < count:
                curve = self.byte()
                if curve == 1:
                    key["curve"] = "stepped"
                elif curve == 2:
                    key["curve"] = self.floats(4)
                elif curve != 0:
                    raise ValueError("不支持的曲线格式")
            frames.append(key)
        return frames

    def animation(self):
        anim = {}
        for group, items, keys in (
            ("slots", self.slots, ("attachment", "color", "twoColor")),
            ("bones", self.bones, ("rotate", "translate", "scale", "shear")),
        ):
            tracks = anim[group] = {}
            for _ in range(self.count()):
                channel = tracks[self.name(items)] = {}
                for _ in range(self.count()):
                    kind = keys[self.byte()]
                    channel[kind] = self.track(kind)
        for group, items in self.constraints.items():
            tracks = anim[group] = {}
            for _ in range(self.count()):
                name = self.name(items)
                if group == "path":
                    channel = tracks[name] = {}
                    for _ in range(self.count()):
                        kind = ("position", "spacing", "mix")[self.byte()]
                        channel[kind] = self.track(kind)
                else:
                    tracks[name] = self.track(group)
        deform = anim["deform"] = {}
        for _ in range(self.count()):
            skin = deform[self.name(self.skins)] = {}
            for _ in range(self.count()):
                shapes = skin[self.name(self.slots)] = {}
                for _ in range(self.count()):
                    key = self.ref()
                    shapes[key] = self.track("deform")
        order = anim["drawOrder"] = []
        for _ in range(self.count()):
            frame = {"time": self.number(), "offsets": []}
            for _ in range(self.count()):
                slot = self.name(self.slots)
                offset = self.var()
                if offset >= (1 << 31):
                    offset -= 1 << 32
                frame["offsets"].append({"slot": slot, "offset": offset})
            order.append(frame)
        anim["events"] = []
        for _ in range(self.count()):
            anim["events"].append({"time": self.number()})
            audio = self.audio_flags[self.var()]
            self.var()
            self.number()
            if self.flag():
                self.text()
            if audio:
                self.floats(2)
        return anim

    def read(self):
        meta = {"hash": self.text(), "spine": self.text()}
        if (meta["spine"] or "").split(".")[:2] != ["3", "8"]:
            raise ValueError(f"不支持的骨骼版本 {str(meta['spine'])[:30]}，请使用 Spine 3.8 导出")
        meta.update(self.fields("x y width height"))
        self.extra = self.flag()
        if self.extra:
            meta.update(fps=self.number(), images=self.text(), audio=self.text())
        self.strings.extend(self.text() for _ in range(self.count()))
        for index in range(self.count(4096)):
            bone = {"name": self.text()}
            if index:
                bone["parent"] = self.name(self.bones)
            bone.update(self.fields("rotation x y scaleX scaleY shearX shearY length"))
            modes = (
                "normal",
                "onlyTranslation",
                "noRotationOrReflection",
                "noScale",
                "noScaleOrReflection",
            )
            bone.update(transform=modes[self.var()], skin=self.flag())
            if self.extra:
                self.color()
            self.bones.append(bone)
        for _ in range(self.count(8192)):
            slot = {"name": self.text(), "bone": self.name(self.bones), "color": self.color()}
            dark = self.color()
            if dark != "ffffffff":
                slot["dark"] = dark[2:]
            slot["attachment"] = self.ref()
            slot["blend"] = ("normal", "additive", "multiply", "screen")[self.var()]
            self.slots.append(slot)
        for group in ("ik", "transform", "path"):
            self.constraints[group] = [self.constraint(group) for _ in range(self.count(4096))]
        self.skin(default=True)
        for _ in range(self.count(4096)):
            self.skin(default=False)
        for _ in range(self.count()):
            self.ref()
            self.var()
            self.number()
            self.text()
            has_audio = self.text() is not None
            self.audio_flags.append(has_audio)
            if has_audio:
                self.floats(2)
        animations = {}
        for _ in range(self.count(2048)):
            name = self.text()
            animations[name] = self.animation()
        if self.pos != len(self.data):
            raise ValueError("骨骼包含未识别的尾部数据")
        return {
            "skeleton": meta,
            "bones": self.bones,
            "slots": self.slots,
            "skins": self.skins,
            "animations": animations,
            **self.constraints,
        }


def decode(data: bytes) -> dict:
    reader = Reader(data)
    try:
        return reader.read()
    except (ValueError, IndexError, struct.error, UnicodeError) as exc:
        raise ValueError(f"读取 Spine 3.8 二进制骨骼失败（偏移 {reader.pos}） - {exc}") from exc
