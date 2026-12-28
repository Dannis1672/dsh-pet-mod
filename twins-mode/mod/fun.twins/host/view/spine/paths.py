"""Place tangent-following bones on the active, possibly deformed, cubic path."""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import replace
from math import atan2, dist, pi, radians

from .vertices import unpack_vertices, world_points


def _sample(curve, u):
    a, b, c, d = curve
    v = 1 - u
    x, y, dx, dy = 0.0, 0.0, 0.0, 0.0
    for (px, py), weight, derivative in zip(
        (a, b, c, d),
        (v**3, 3 * u * v**2, 3 * u**2 * v, u**3),
        (-(v**2), v**2 - 2 * v * u, 2 * v * u - u**2, u**2),
    ):
        x += weight * px
        y += weight * py
        dx += derivative * px
        dy += derivative * py
    return (x, y), atan2(dy, dx)


def _lengths(curve, steps):
    cumulative, previous, total = [], curve[0], 0.0
    for i in range(1, steps + 1):
        point = _sample(curve, i / steps)[0]
        total += dist(point, previous)
        cumulative.append(total)
        previous = point
    return cumulative


def _interval(ends, distance):
    i = min(bisect_left(ends, distance), len(ends) - 1)
    start = ends[i - 1] if i else 0.0
    return i, (distance - start) / max(1e-8, ends[i] - start)


class _Path:
    def __init__(self, points, spec):
        self.closed = spec.get("closed", False)
        self.constant = spec.get("constantSpeed", True)
        points = points[1:] + points[:2] if self.closed else points[1:-1]
        if len(points) < 4 or (len(points) - 1) % 3:
            raise ValueError("路径附件缺少三次贝塞尔控制点")
        self.curves = [points[i : i + 4] for i in range(0, len(points) - 1, 3)]
        self.segments = {}
        if self.constant:
            self.ends = []
            length = 0
            for c in self.curves:
                length += _lengths(c, 4)[-1]
                self.ends.append(length)
        else:
            self.ends = spec["lengths"][: len(self.curves)]
            if len(self.ends) != len(self.curves) or self.ends != sorted(self.ends):
                raise ValueError("路径曲线长度错误")
        self.length = self.ends[-1]

    def at(self, distance):
        if self.closed:
            distance %= max(1e-8, self.length)
        elif distance < 0 or distance > self.length:
            # Open curves extend along their endpoint tangents.
            if distance < 0:
                a, b = self.curves[0][:2]
                origin = a
            else:
                distance -= self.length
                a, b = self.curves[-1][-2:]
                origin = b
            k = distance / max(1e-8, dist(a, b))
            x, y = b[0] - a[0], b[1] - a[1]
            return (origin[0] + k * x, origin[1] + k * y), atan2(y, x)
        i, fraction = _interval(self.ends, distance)
        curve = self.curves[i]
        if self.constant:
            if i not in self.segments:
                self.segments[i] = _lengths(curve, 10)
            arc = self.segments[i]
            j, local = _interval(arc, fraction * arc[-1])
            fraction = (j + local) / len(arc)
        return _sample(curve, fraction)


class PathConstraint:
    def __init__(self, spec, data, skin, index):
        if spec.get("rotateMode", "tangent").lower() != "tangent" or spec.get("spacingMode") == "length":
            raise ValueError("当前路径约束支持 tangent 旋转和 fixed、percent 间距")
        self.slot = spec["target"]
        slot = next((v for v in data["slots"] if v["name"] == self.slot), None)
        if slot is None:
            raise ValueError(f"找不到路径插槽 {self.slot}")
        self.parent = index[slot["bone"]]
        self.initial = slot.get("attachment")
        skins = data["skins"]
        if isinstance(skins, list):
            default = next((s.get("attachments", {}) for s in skins if s["name"] == "default"), {})
        else:
            default = skins.get("default", {})
        raw = {**default.get(self.slot, {}), **skin.get("attachments", {}).get(self.slot, {})}
        self.shapes = {
            key: (item, *unpack_vertices(item["vertices"], item["vertexCount"], len(index)))
            for key, item in raw.items()
            if item.get("type") == "path"
        }

    def apply(self, spec, bones, world, clip, t):
        track = clip.slots.get(self.slot, {}).get("attachment")
        key = track.sample(t, self.initial) if track else self.initial
        if key not in self.shapes:
            return
        shape, vertices, weighted = self.shapes[key]
        track = clip.deforms.get((self.slot, key))
        offsets = track.sample(t, {}) if track else {}
        parent = world[self.parent]
        points = world_points(vertices, weighted, parent, world, offsets)
        path = _Path(points, shape)
        tracks = clip.paths.get(spec["name"], {})

        def value(channel, *default):
            return tracks[channel].sample(t, default) if channel in tracks else default

        (position,) = value("position", spec.get("position", 0))
        (spacing,) = value("spacing", spec.get("spacing", 0))
        rotate, translate = value("mix", spec.get("rotateMix", 1), spec.get("translateMix", 1))
        if spec.get("positionMode", "percent") == "percent":
            position *= path.length
        if spec.get("spacingMode", "percent") == "percent":
            spacing *= path.length
        offset = radians(spec.get("rotation", 0)) * (-1 if parent.reflect() else 1)
        for i, bone in enumerate(bones):
            (x, y), angle = path.at(position + i * spacing)
            old = world[bone]
            delta = (angle + offset - atan2(old.b, old.a) + pi) % (2 * pi) - pi
            world[bone] = replace(
                old.rotate(delta * rotate),
                x=old.x + translate * (x - old.x),
                y=old.y + translate * (y - old.y),
            )
