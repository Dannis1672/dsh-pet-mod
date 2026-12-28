"""Draw textured bones, meshes and clipping paths into a transparent Qt frame. No GPU or web view."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath, QTransform

from .. import catalog
from ..ground import STANDING
from ..routine import TURN_POINT
from . import climb, turning
from .life_poses import jaw_opening
from .motions import Motion
from .rest import RestAction, resolve, rest_bones
from .rest import setup as setup_rest
from .rig import Matrix, Rig, local_matrix
from .seat import draw_case
from .timeline import ClipData, rgba
from .vertices import unpack_vertices, world_points

WHITE = (1.0, 1.0, 1.0, 1.0)
UNIT = QRectF(0, 0, 1, 1)
BLEND = {
    "normal": QPainter.CompositionMode.CompositionMode_SourceOver,
    "additive": QPainter.CompositionMode.CompositionMode_Plus,
    "multiply": QPainter.CompositionMode.CompositionMode_Multiply,
    "screen": QPainter.CompositionMode.CompositionMode_Screen,
}


@dataclass
class Shape:
    deform_name: str
    tint: tuple
    vertices: list
    weighted: bool
    region: object
    mesh: tuple = ()
    clip_end: str | None = None
    cached_key: tuple | None = None
    cached_image: QImage | None = None


def _shape(regions, key, spec, bone_count):
    kind = spec.get("type", "region")
    if kind == "clipping":
        points, weighted = unpack_vertices(spec["vertices"], spec["vertexCount"], bone_count)
        return Shape(key, WHITE, points, weighted, None, clip_end=spec.get("end"))
    if kind in ("boundingbox", "point", "path"):
        return None
    if kind not in ("region", "mesh", "linkedmesh"):
        raise ValueError(f"不支持的附件类型：{kind}")
    path = spec.get("path") or spec.get("name") or key
    if path not in regions:
        raise ValueError(f"图集缺少区域 {path}")
    region = regions[path]
    if kind == "region":
        basis = local_matrix(spec)
        w, h = spec.get("width", region.original_w), spec.get("height", region.original_h)
        coords = region.corners()
        points = [basis.point((u - 0.5) * w, (0.5 - v) * h) for u, v in coords]
        mesh = ()
        weighted = False
    else:
        texs = spec["uvs"]
        n = len(texs) // 2
        points, weighted = unpack_vertices(spec["vertices"], n, bone_count)
        uv = [region.tex(u, v) for u, v in zip(texs[::2], texs[1::2])]
        indices = spec["triangles"]
        if (
            not indices
            or len(indices) % 3
            or len(indices) > 400000
            or any(not isinstance(i, int) or not 0 <= i < n for i in indices)
        ):
            raise ValueError(f"模型网格索引错误：{path}")
        mesh = tuple(_triangles(indices, uv))
        if not mesh:
            raise ValueError(f"网格缺少有效三角形：{path}")
    deform = spec["parent"] if spec.get("parent") and spec.get("deform", True) else key
    return Shape(deform, rgba(spec.get("color", "ffffffff")), points, weighted, region, mesh)


def _draw_order(slots, offsets):
    if not offsets:
        return slots
    changes = {o["slot"]: o["offset"] for o in offsets}
    pending, fixed = [], {}
    for i, slot in enumerate(slots):
        if slot["name"] in changes:
            dest = i + int(changes[slot["name"]])
            if dest in fixed or not 0 <= dest < len(slots):
                raise ValueError("插槽绘制顺序无效")
            fixed[dest] = slot
        else:
            pending.append(slot)
    fill = iter(pending)
    return [fixed[i] if i in fixed else next(fill) for i in range(len(slots))]


def _tint(shape, color, dark):
    """Apply two-colour tint only to the current attachment, caching its last tint."""
    r, g, b, a = (max(0.0, min(1.0, x * y)) for x, y in zip(color, shape.tint))
    if (r, g, b) == (1, 1, 1) and not any(dark):
        return shape.region.image, a
    key = (r, g, b, *dark)
    if shape.cached_key != key:
        image = shape.region.image.convertToFormat(QImage.Format.Format_RGBA8888)
        buf = image.bits()
        for i, (light, low) in enumerate(zip((r, g, b), dark)):
            lut = bytes(max(0, min(255, round(low * 255 + (light - low) * c))) for c in range(256))
            buf[i::4] = bytes(buf[i::4]).translate(lut)
        shape.cached_key = key
        shape.cached_image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    return shape.cached_image, a


def _basis(a, b, c):
    return QTransform(b[0] - a[0], b[1] - a[1], c[0] - a[0], c[1] - a[1], a[0], a[1])


def _polygon(points):
    path = QPainterPath()
    path.moveTo(*points[0])
    for p in points[1:]:
        path.lineTo(*p)
    path.closeSubpath()
    return path


def _triangles(indices, uv):
    # Texture-space inverse matrices do not change when the skeleton moves.
    for offset in range(0, len(indices), 3):
        i, j, k = indices[offset : offset + 3]
        inverse, ok = _basis(uv[i], uv[j], uv[k]).inverted()
        if ok:
            yield i, j, k, inverse, _polygon([uv[i], uv[j], uv[k]])


def _draw_shape(p, shape, points, image, camera):
    if not shape.mesh:
        i = shape.region.rotation // 90
        p.setTransform(_basis(points[i], points[(i + 1) % 4], points[(i + 3) % 4]) * camera)
        p.drawImage(UNIT, image)
        return
    for i, j, k, inverse, triangle in shape.mesh:
        m = inverse * _basis(points[i], points[j], points[k]) * camera
        if m.isInvertible():
            p.save()
            p.setTransform(m)
            p.setClipPath(triangle, Qt.ClipOperation.IntersectClip)
            p.drawImage(0, 0, image)
            p.restore()


def _ease(t):
    u = min(1.0, max(0.0, t))
    return u * u * (3 - 2 * u)


def _roll(phase):
    """The airborne root rotates about the tucked torso, before mesh skinning."""
    air = (phase - 0.18) / 0.60
    if not 0 < air < 1:
        return None
    # Rotational speed peaks with knees tucked. Spread out for landing.
    angle = -math.tau * air + math.sin(math.tau * air)
    co, si = math.cos(angle), math.sin(angle)
    x, y = 17, 203
    lift = 15 * math.sin(math.pi * air) ** 2
    return Matrix(co, si, -si, co, x * (1 - co) + y * si, y * (1 - co) - x * si + lift)


def _grin(points, amount):
    # Stretch the existing smile very slightly and curl one corner
    # relative to the cheek. Retain the original lip texture and teeth.
    left, right = min(x for x, _ in points), max(x for x, _ in points)
    middle = 0.5 * (left + right)
    width = max(1, right - left)
    return [
        (
            x + amount * 0.31 * (x - middle),
            y + amount * (4.4 * ((right - x) / width) ** 2 - 1.6 + 2.7 * ((x - left) / width) ** 4),
        )
        for x, y in points
    ]


class Renderer:
    def __init__(self, export, idle, grounded=()):
        data = export.data
        settings = export.settings
        all_skins = data.get("skins", [])
        if isinstance(all_skins, list):
            all_skins = {s["name"]: s for s in all_skins}
        else:
            all_skins = {k: {"attachments": v} for k, v in all_skins.items()}
        name = settings.get("skin", "default" if "default" in all_skins else next(iter(all_skins), ""))
        if name not in all_skins:
            raise ValueError(f"找不到模型皮肤 {name}")
        skin = all_skins[name]
        skins = list(dict.fromkeys(k for k in ("default", name) if k in all_skins))
        self.rig = Rig(data, skin)
        self.clips = {k: ClipData(a, skins) for k, a in data["animations"].items()}
        additions = settings.get("motions", {})
        if not isinstance(additions, dict) or len(additions) > 64:
            raise ValueError("motions 应为对象，最多支持 64 个叠加动作")
        self.clips.update({k: Motion(k, v, self.clips, self.rig) for k, v in additions.items()})
        self.slots = []
        for slot in data["slots"]:
            bone = self.rig.index[slot["bone"]]
            slot_name = slot["name"]
            raw = {}
            for key in skins:
                raw.update(all_skins[key].get("attachments", {}).get(slot_name, {}))
            shapes = {}
            for key, spec in raw.items():
                if spec.get("parent"):
                    parent_skin = spec.get("skin") or "default"
                    parent = all_skins[parent_skin]["attachments"][slot_name][spec["parent"]]
                    spec = {**parent, **spec, "path": spec.get("path") or spec.get("name") or key}
                shapes[key] = _shape(export.regions, key, spec, len(self.rig.specs))
            self.slots.append(
                {
                    "name": slot_name,
                    "shapes": shapes,
                    "bone": bone,
                    "active": self.rig.enabled[bone],
                    "key": slot.get("attachment"),
                    "color": rgba(slot.get("color", "ffffffff")),
                    "dark": rgba(slot.get("dark", "000000"))[:3],
                    "blend": BLEND[slot.get("blend", "normal")],
                }
            )
        self.can_turn = turning.compatible(self, idle)
        self.support_bones = self.gesture_bones = self.standing_gestures = frozenset()
        if self.can_turn:
            # Some portions of the supplied rest loop rock onto one toe.
            # Keep the timed eyelids and all authored offsets, without
            # borrowing a different hip/ankle position for a held pose.
            bones = self.clips[idle].bones
            self.support_bones = frozenset(
                n
                for n in bones
                if n == "F_Hip" or any(part in n for part in ("Leg", "Foot", "Calf", "Thigh"))
            )
            self.gesture_bones = frozenset(n for n in bones if "Eye" not in n and "Sclera" not in n)
            duet = export.manifest.get("duet") or {}
            named = duet.get("clips", {}) if isinstance(duet, dict) else {}
            if isinstance(named, dict):
                self.standing_gestures = frozenset(
                    self.clips.get(named.get(k))
                    for k in ("look", "brake", "yawn", "stretch", "invite", "beckon", "taste")
                    if isinstance(named.get(k), str)
                    and getattr(self.clips.get(named[k]), "source", None) == idle
                )
        self._fit(idle, settings)
        self.seat = settings.get("seat")
        self.seat_height = float(settings.get("height", 248))
        self.floors = {}
        overrides = settings.get("floorByAnimation", {})
        if not isinstance(overrides, dict):
            raise TypeError("floorByAnimation 应为动作名到地面高度的映射")
        for name, y in overrides.items():
            if name not in self.clips or not math.isfinite(float(y)):
                raise ValueError(f"动作 {name} 的地面高度无效")
            self.floors[name] = float(y)
        # Sitting and sleeping rigs can use a separate furniture origin.
        # Fit these once so that breathing never shifts the camera.
        for name in set(grounded) - self.floors.keys():
            clip = self.clips[name]
            self.floors[name] = min(
                (
                    point[1]
                    for step in range(8)
                    for _, shape, vertices, _ in self.geometry(clip, clip.duration * step / 8)
                    if shape and shape.region
                    for point in vertices
                ),
                default=self.floor,
            )

        self.rest = setup_rest(self, idle)
        self.can_climb = climb.compatible(self)

    def climb_frame(self, pose):
        if not self.can_climb:
            return None
        return self.frame("Relax", min(pose.elapsed, 1.82) * 0.48, grip=pose)

    def geometry(self, clip, t, effort=1.0, transfer=None, grip=None):
        if isinstance(clip, RestAction):
            clip, t, transfer, _ = resolve(self, clip.sample(t))
        offsets = None
        sky = getattr(clip, "airborne", False) and 0.18 < t / clip.duration < 0.78
        planted = self.support_bones if effort is STANDING else ()
        opening = grin = yaw = tuck = 0.0
        roll = None
        forward_glove = whisper = False
        if isinstance(clip, Motion):
            if clip in self.standing_gestures:
                planted = self.gesture_bones
            forward_glove = (
                clip.snack and "F_R_Hand_II_B" in self.rig.index and 0.15 < t / clip.duration < 0.81
            )
            whisper = clip.whisper and 0.16 < t / clip.duration < 0.84
            if clip.bite:
                opening = jaw_opening(t)
                grin = _ease((t - 6.31) / 0.20) * _ease((6.85 - t) / 0.20)
            if clip.pivot:
                yaw = 1 - _ease(t / clip.duration)
            elif clip.offer_height is not None:
                yaw = _ease((t - 3.94) / (TURN_POINT - 3.94)) * (1 - _ease((t - TURN_POINT) / 0.54))
            if clip.flip:
                phase = t / clip.duration
                roll = _roll(phase)
                tuck = _ease((phase - 0.19) / 0.12) * _ease((0.77 - phase) / 0.12)
            clip, t, offsets = clip.sample(t, effort)
        if grip:
            bones = climb.solve(self, clip, t, grip)
        elif transfer:
            bones = transfer.bones(self.rig)
        elif getattr(clip, "sheath_lift", 0):
            bones = rest_bones(self.rig, clip, t)
        else:
            bones = self.rig.pose(clip, t, offsets, planted=planted)
        if yaw or tuck:
            # Only the equipment and hem move into depth. Keep the whole head intact.
            hip = bones[self.rig.index["F_Hip"]].x
            for key, index in self.rig.index.items():
                if key.startswith("F_Weapon"):
                    amount = 0.87 * yaw + 0.39 * tuck
                elif yaw and key.startswith(("F_Coat_L", "F_Coat_R")):
                    amount = 0.39 * yaw
                else:
                    continue
                bones[index] = Matrix(a=1 - amount, x=hip * amount) @ bones[index]
        if roll is not None:
            bones = [roll @ joint for joint in bones]
        if opening > 0.2:
            # Only the open-mouth mesh changes aperture. Keep the original
            # upper lip, teeth and cheek line in the supplied face's space.
            index = self.rig.index["F_OpenMouth"]
            bones[index] = bones[index] @ Matrix(a=0.73, d=opening, y=-0.15)
        slots = _draw_order(self.slots, clip.order.sample(t) if clip.order else None)
        if grip and 0.16 < grip.time < 1.41:
            slots = sorted(slots, key=lambda slot: climb.foreground(slot["name"]))
        if forward_glove or whisper:
            # Draw the raised glove on the near side of the fringe.
            parts = ("F_R_Hand_II_", "F_Forearm_R")
            if whisper and "F_R_Forearm" in self.rig.index:
                parts = ("F_R_Hand", "F_R_Forearm")
            slots = sorted(slots, key=lambda slot: slot["name"].startswith(parts))
        for slot in slots:
            name = slot["name"]
            if sky and name == "shadow":
                continue
            origin, clock = transfer.source(name) if transfer else (clip, t)
            tracks = origin.slots.get(name, {})
            key = slot["key"]
            if "attachment" in tracks:
                key = tracks["attachment"].sample(clock, key)
            if opening > 0.2 and name in ("F_OpenMouth", "F_SmileMouth"):
                key = name if name == "F_OpenMouth" else None
            shape = slot["shapes"].get(key)
            if not shape or not slot["active"]:
                yield name, None, None, None
                continue
            light, dark = slot["color"], slot["dark"]
            if "color" in tracks:
                light = tracks["color"].sample(clock, light)
            if "twoColor" in tracks:
                pair = tracks["twoColor"].sample(clock)
                if pair:
                    light, dark = pair[:4], pair[4:]
            if light[3] <= 0 or shape.tint[3] <= 0:
                yield name, None, None, None
                continue
            if transfer:
                offsets = transfer.deform(name, shape.deform_name)
                light = (*light[:3], light[3] * transfer.opacity(name))
            else:
                track = clip.deforms.get((name, shape.deform_name))
                offsets = track.sample(t, {}) if track else {}
            points = world_points(shape.vertices, shape.weighted, bones[slot["bone"]], bones, offsets)
            if transfer:
                points = transfer.drape(name, points)
            if grin and name == "F_SmileMouth":
                points = _grin(points, grin)
            paint = (slot["blend"], _tint(shape, light, dark)) if shape.region else None
            yield name, shape, points, paint

    def _fit(self, idle, settings):
        # One fixed camera per pet: idle breathing, jumping and sitting never
        # trigger a per-frame re-fit, which would slide the feet on the desktop.
        clip = self.clips[idle]
        points = []
        for f in (0, 0.25, 0.5, 0.75):
            for _, shape, vertices, _ in self.geometry(clip, f * clip.duration):
                if shape and shape.region:
                    points.extend(vertices)
        if not points:
            raise ValueError(f"待机动作 {idle} 没有可见附件，请检查皮肤或动画映射")
        xs, ys = zip(*points)
        width = max(xs) - min(xs)
        height = max(ys) - min(ys)
        if min(width, height) <= 0:
            raise ValueError("骨骼模型尺寸无效")
        units = float(settings.get("designHeight", height))
        self.cx = float(settings.get("centerX", (min(xs) + max(xs)) / 2))
        self.floor = float(settings.get("floorY", min(ys)))
        if units <= 0:
            raise ValueError("designHeight 应大于零")
        self.scale = min(max(32, min(310, float(settings.get("height", 248)))) / units, 580 / width)
        self.xscale = -self.scale if settings.get("facing") == "right" else self.scale
        if not all(map(math.isfinite, (self.cx, self.floor, self.scale))):
            raise ValueError("骨骼显示比例无效")

    def frame(self, name, t, effort=1.0, rest=None, *, grip=None):
        motion = self.clips[name]
        transfer = None
        seat = 1.0 if name == "Sit" else 0.0
        floor = self.floors.get(name, self.floor)
        if isinstance(motion, RestAction):
            pose = rest or motion.sample(t)
            motion, t, transfer, floor = resolve(self, pose)
            seat = pose.seat
        w, h = catalog.CANVAS_W, catalog.CANVAS_H
        image = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        camera = QTransform(
            self.xscale,
            0,
            0,
            -self.scale,
            w / 2 - self.xscale * self.cx,
            catalog.FEET_Y + self.scale * floor,
        )
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        clipping, end = False, None
        try:
            if seat > 0.0 and self.seat in ("crimson", "indigo"):
                painter.save()
                painter.setOpacity(seat)
                painter.translate((1 - seat) * 24, 0)
                draw_case(painter, self.seat, self.seat_height)
                painter.restore()
            for slot, shape, points, paint in self.geometry(motion, t, effort, transfer, grip):
                if shape and not shape.region and not clipping:
                    painter.save()
                    painter.setTransform(camera)
                    painter.setClipPath(_polygon(points))
                    clipping, end = True, shape.clip_end
                elif paint is not None:
                    blend, (tex, opacity) = paint
                    painter.setCompositionMode(blend)
                    painter.setOpacity(opacity)
                    _draw_shape(painter, shape, points, tex, camera)
                if clipping and end == slot:
                    painter.restore()
                    clipping = False
        finally:
            if clipping:
                painter.restore()
            painter.end()
        clip = self.clips[name]
        if getattr(clip, "snack", False):
            from PySide6.QtCore import QPointF

            from .biscuit import eat

            eat(image, self, name, t / clip.duration, QPointF(w / 2, catalog.FEET_Y))
        return image
