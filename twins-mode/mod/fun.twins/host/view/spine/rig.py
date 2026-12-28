"""Planar forward kinematics, optional IK and transform constraints."""

from __future__ import annotations

from dataclasses import dataclass
from math import acos, atan2, cos, hypot, pi, radians, sin

from .paths import PathConstraint


@dataclass(frozen=True, slots=True)
class Matrix:
    a: float = 1.0
    b: float = 0.0
    c: float = 0.0
    d: float = 1.0
    x: float = 0.0
    y: float = 0.0
    rotation: float | None = None  # Local rotation before shear, for noScale inheritance.

    def point(self, x, y):
        return self.a * x + self.c * y + self.x, self.b * x + self.d * y + self.y

    def __matmul__(self, child):
        return Matrix(
            self.a * child.a + self.c * child.b,
            self.b * child.a + self.d * child.b,
            self.a * child.c + self.c * child.d,
            self.b * child.c + self.d * child.d,
            *self.point(child.x, child.y),
        )

    def rotate(self, angle):
        co, si = cos(angle), sin(angle)
        return Matrix(
            self.a * co - self.b * si,
            self.a * si + self.b * co,
            self.c * co - self.d * si,
            self.c * si + self.d * co,
            self.x,
            self.y,
        )

    def reflect(self):
        return self.a * self.d < self.c * self.b

    def inherit(self, child, mode):
        if mode == "normal":
            return self @ child
        x, y = self.point(child.x, child.y)
        if mode == "onlytranslation":
            return Matrix(child.a, child.b, child.c, child.d, x, y)
        length = max(1e-8, hypot(self.a, self.b))
        if mode == "norotationorreflection":
            basis = Matrix(
                length,
                0,
                (self.a * self.c + self.b * self.d) / length,
                abs(self.a * self.d - self.b * self.c) / length,
            )
        else:
            flip = -1 if self.reflect() and mode == "noscale" else 1
            # Normalise the child's direction *after* projecting it through
            # the parent. Removing the parent's scale first rotates fingers
            # incorrectly beneath a non-uniformly stretched hand.
            angle = child.rotation if child.rotation is not None else atan2(child.b, child.a)
            co, si = cos(angle), sin(angle)
            ux, uy = self.a * co + self.c * si, self.b * co + self.d * si
            size = max(1e-8, hypot(ux, uy))
            ux, uy = ux / size, uy / size
            basis = Matrix(ux, uy, -flip * uy, flip * ux)
            child = child.rotate(-angle)
        product = basis @ child
        return Matrix(product.a, product.b, product.c, product.d, x, y)


def local_matrix(spec, tracks=None, time=0, offset=None):
    x, y = spec.get("x", 0), spec.get("y", 0)
    rot = spec.get("rotation", 0)
    hx, hy = spec.get("shearX", 0), spec.get("shearY", 0)
    sx, sy = spec.get("scaleX", 1), spec.get("scaleY", 1)
    if tracks:
        for key, track in tracks.items():
            pair = track.sample(time)
            if pair is None:
                continue
            if key == "rotate":
                rot += pair[0]
            elif key == "translate":
                x += pair[0]
                y += pair[1]
            elif key == "scale":
                sx *= pair[0]
                sy *= pair[1]
            elif key == "shear":
                hx += pair[0]
                hy += pair[1]
    if offset:
        rot += offset[0]
        x += offset[1]
        y += offset[2]
    rx, ry = radians(rot + hx), radians(rot + hy)
    return Matrix(sx * cos(rx), sx * sin(rx), -sy * sin(ry), sy * cos(ry), x, y, radians(rot))


def _arc(angle):
    return (angle + pi) % (2 * pi) - pi


class Rig:
    def __init__(self, data, skin):
        self.specs = data["bones"]
        self.index = {}
        self.parents = []
        self.modes = []
        self.rest = []
        self.enabled = []
        for i, spec in enumerate(self.specs):
            name = spec["name"]
            if not name or name in self.index:
                raise ValueError(f"骨骼名称为空或重复：{name}")
            parent = self.index[spec["parent"]] if spec.get("parent") else -1
            self.parents.append(parent)
            self.index[name] = i
            self.modes.append(spec.get("transform", "normal").lower())
            self.rest.append(local_matrix(spec))
            self.enabled.append(not spec.get("skin") or name in skin.get("bones", ()))
        self.constraints = []
        for kind in ("ik", "transform", "path"):
            for spec in data.get(kind, []):
                if spec.get("skin") and spec["name"] not in skin.get(kind, []):
                    continue
                bones = [self.index[b] for b in spec["bones"]]
                if not bones:
                    raise ValueError("约束没有目标骨骼")
                target = (
                    PathConstraint(spec, data, skin, self.index)
                    if kind == "path"
                    else self.index[spec["target"]]
                )
                self.constraints.append((spec.get("order", 0), kind, spec, bones, target))
        self.constraints.sort(key=lambda c: c[0])

    def pose(self, clip, t, offsets=None, *, planted=()):
        locals_ = self.rest.copy()
        for name, tracks in clip.bones.items():
            i = self.index[name]
            at = 0.0 if name in planted else t
            locals_[i] = local_matrix(self.specs[i], tracks, at, offsets.get(name) if offsets else None)
        if offsets:
            for name in offsets.keys() - clip.bones.keys():
                i = self.index[name]
                locals_[i] = local_matrix(self.specs[i], offset=offsets[name])
        world = []
        for i, local in enumerate(locals_):
            p = self.parents[i]
            world.append(world[p].inherit(local, self.modes[i]) if p >= 0 else local)
        for _, kind, spec, bones, target in self.constraints:
            timeline = clip.constraints.get((kind, spec["name"]))
            params = timeline.sample(t) if timeline else None
            if kind == "ik":
                self._ik(spec, bones, world[target], world, locals_, params)
            elif kind == "path":
                target.apply(spec, bones, world, clip, t)
            else:
                mixes = params or tuple(
                    spec.get(k, 1) for k in ("rotateMix", "translateMix", "scaleMix", "shearMix")
                )
                for i in bones:
                    if spec.get("local", False):
                        locals_[i] = _transfer(locals_[i], locals_[target], mixes, spec)
                        p = self.parents[i]
                        world[i] = world[p].inherit(locals_[i], self.modes[i]) if p >= 0 else locals_[i]
                    else:
                        world[i] = _transfer(world[i], world[target], mixes, spec)
            # Only recompute children of modified bones.
            dirty = set(bones)
            for i in range(min(bones) + 1, len(world)):
                p = self.parents[i]
                if p in dirty and i not in dirty:
                    world[i] = world[p].inherit(locals_[i], self.modes[i])
                    dirty.add(i)
        return world

    def _ik(self, spec, chain, target, world, local, params):
        mix, softness, bend, compress, stretch = params or (
            spec.get("mix", 1),
            spec.get("softness", 0),
            spec.get("bendPositive", True),
            spec.get("compress", False),
            spec.get("stretch", False),
        )
        if mix <= 0:
            return
        i = chain[0]
        base = world[i]
        dx, dy = target.x - base.x, target.y - base.y
        aim, distance = atan2(dy, dx), hypot(dx, dy)
        if len(chain) == 1:
            length = self.specs[i].get("length", 0) * hypot(base.a, base.b)
            if length > 1e-6 and ((compress and distance < length) or (stretch and distance > length)):
                scale = 1 + mix * (distance / length - 1)
                base = base @ Matrix(a=scale, d=scale if spec.get("uniform") else 1)
            world[i] = base.rotate(_arc(aim - atan2(base.b, base.a)) * mix)
            return
        j = chain[1]
        tip = world[j]
        vx, vy = tip.x - base.x, tip.y - base.y
        a = hypot(vx, vy)
        b = self.specs[j].get("length", 0) * hypot(tip.a, tip.b)
        if min(a, b, distance) < 1e-6:
            return
        if softness > 0 and distance > a + b - softness:
            beyond = distance - (a + b - softness)
            distance -= beyond * beyond / (beyond + softness)
        sign = 1 if bend != base.reflect() else -1
        shoulder = aim - sign * acos(
            max(-1, min(1, (a * a + distance * distance - b * b) / (2 * a * distance)))
        )
        elbow = aim + sign * acos(
            max(-1, min(1, (b * b + distance * distance - a * a) / (2 * b * distance)))
        )
        turn = _arc(shoulder - atan2(vy, vx))
        elbow_turn = _arc(elbow - atan2(tip.b, tip.a) - turn)
        if stretch and distance > a + b:
            base = base @ Matrix(a=1 + mix * (distance / (a + b) - 1))
        world[i] = base.rotate(turn * mix)
        child = local[j].rotate(elbow_turn * mix * (-1 if base.reflect() else 1))
        world[j] = world[i].inherit(child, self.modes[j])


def _transfer(old, target, mixes, spec):
    rotation, translate, scale, shear = mixes
    relative = spec.get("relative", False)
    tx, ty = target.point(spec.get("x", 0), spec.get("y", 0))
    angle = atan2(target.b, target.a) + radians(spec.get("rotation", 0))
    if not relative:
        tx -= old.x
        ty -= old.y
        angle -= atan2(old.b, old.a)
    rotated = old.rotate(rotation * _arc(angle))
    ax, ay = atan2(rotated.b, rotated.a), atan2(rotated.d, rotated.c)
    lx, ly = hypot(old.a, old.b), hypot(old.c, old.d)
    delta_x = hypot(target.a, target.b) + spec.get("scaleX", 0)
    delta_y = hypot(target.c, target.d) + spec.get("scaleY", 0)
    lx += scale * ((delta_x - 1) * lx if relative else delta_x - lx)
    ly += scale * ((delta_y - 1) * ly if relative else delta_y - ly)
    angle_gap = atan2(target.d, target.c) - atan2(target.b, target.a)
    ay += shear * _arc(angle_gap + radians(spec.get("shearY", 0)) - (pi / 2 if relative else ay - ax))
    return Matrix(
        cos(ax) * lx,
        sin(ax) * lx,
        cos(ay) * ly,
        sin(ay) * ly,
        old.x + tx * translate,
        old.y + ty * translate,
    )
