"""Rest poses for matching front-facing rigs. Resolve IK before interpolating joints."""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import acos, atan2, cos, hypot, pi, sin

from .rig import Matrix

# Travel time along one continuous path. The clock can change direction at any point.
SITTING = 1.14
LYING = SITTING + 1.52
PAUSE = 0.32


def _ease(x, start=0.0, stop=1.0):
    a = min(1.0, max(0.0, (x - start) / (stop - start)))
    return a * a * (3 - 2 * a)


def _span(a, b, u):
    return a + (b - a) * u


def _arc(a):
    return (a + pi) % (2 * pi) - pi


@dataclass(frozen=True, slots=True)
class RestPose:
    depth: float = 0.0
    idle: float = 0.0
    sit: float = 0.0
    sleep: float = 0.0

    @property
    def seat(self):
        if self.depth <= SITTING:
            return _ease(self.depth / SITTING, 0.05, 0.47)
        return 1 - _ease((self.depth - SITTING) / (LYING - SITTING), 0.10, 0.46)


def _advance(origin, t, pause):
    depth = origin + t
    if pause and depth > SITTING:
        depth = max(SITTING, depth - PAUSE)
    return depth


class RestAction:
    """Enter once, breathe in the source loop and get up once, even in short duets."""

    def __init__(self, name, loop):
        self.target = LYING if name == "Sleep" else SITTING
        self.loop = loop.duration
        self.travel = self.target + (PAUSE if self.target == LYING else 0)
        self.duration = self.travel * 2 + max(6.8 if name == "Sleep" else 4.0, self.loop)

    def sample(self, t, source=None):
        p = source or RestPose()
        t = min(self.duration, max(0.0, t))
        lying = self.target == LYING
        pause = lying and p.depth < SITTING
        inbound = abs(self.target - p.depth) + (PAUSE if pause else 0)
        if t < inbound:
            z = p.depth - t if p.depth > self.target else _advance(p.depth, t, pause)
            return replace(p, depth=z)
        leave = self.duration - self.travel
        held = max(0.0, min(t, leave) - inbound)
        if lying:
            p = replace(p, sleep=(p.sleep + held) % self.loop)
        else:
            p = replace(p, sit=(p.sit + held) % self.loop)
        z = self.target if t <= leave else _advance(0.0, self.duration - t, lying)
        return replace(p, depth=min(self.target, z))


def setup(renderer, idle):
    """Keep user-defined and generic Spine tracks unchanged."""
    required = {"Relax", "Sit", "Sleep"}
    if idle != "Relax" or not required <= renderer.clips.keys():
        return None
    if renderer.seat not in ("crimson", "indigo"):
        return None
    lap = renderer.seat == "crimson"
    legs = _legs(lap)
    if not {"F_Hip", "F_Waist", "F_Chest", *(k for leg in legs for k in leg)} <= renderer.rig.index.keys():
        return None
    raw = {name: renderer.clips[name] for name in required}
    if not lap and "Sleep" in renderer.floors:
        # The low sword tip in this export sits 18 units below the resting
        # thigh. Lay the scabbards alongside the body instead of propping it up.
        raw["Sleep"].sheath_lift = 17.0
        renderer.floors["Sleep"] += raw["Sleep"].sheath_lift
    for name in ("Sit", "Sleep"):
        renderer.clips[name] = RestAction(name, raw[name])
    return raw


def rest_bones(rig, clip, t):
    bones = rig.pose(clip, t)
    lift = getattr(clip, "sheath_lift", 0)
    if lift:
        for name, i in rig.index.items():
            if name.startswith("F_Weapon"):
                bones[i] = replace(bones[i], y=bones[i].y + lift)
    return bones


def _legs(lap):
    if lap:
        return [(f"F_{s}_Leg", f"F_{s}_Calf", f"F_{s}_Foot") for s in "LR"]
    return [(f"F_Thigh_{s}", f"F_Calf_{s}", f"F_Foot_{s}") for s in "LR"]


def _bearing(m):
    return atan2(m.b, m.a)


def _affine(a, b, t, x, y, turn):
    # Interpolate orientation, length and shear separately so a large turn
    # cannot shrink the face or the coat at the middle of the motion.
    angle = _bearing(a) + turn
    sx = _span(hypot(a.a, a.b), hypot(b.a, b.b), t)
    sy = _span(hypot(a.c, a.d), hypot(b.c, b.d), t)
    v = atan2(a.d, a.c) - _bearing(a)
    w = atan2(b.d, b.c) - _bearing(b)
    if a.reflect() != b.reflect():
        w += pi
        sy *= 1 - 2 * t
    cross = angle + v + _arc(w - v) * t
    return Matrix(sx * cos(angle), sx * sin(angle), sy * cos(cross), sy * sin(cross), x, y)


def _project(a, b, parent, t, x, y):
    """Carry the child along an arc about its parent, preserving segment length."""
    p0, p1, p = parent
    angle = _bearing(p)
    h = angle - _bearing(p0)
    k = angle - _bearing(p1)
    ax, ay = a.x - p0.x, a.y - p0.y
    bx, by = b.x - p1.x, b.y - p1.y
    return (
        p.x + _span(ax * cos(h) - ay * sin(h), bx * cos(k) - by * sin(k), t) + x,
        p.y + _span(ax * sin(h) + ay * cos(h), bx * sin(k) + by * cos(k), t) + y,
    )


def _distance(a, b):
    return hypot(b.x - a.x, b.y - a.y)


def _place_leg(indices, start, end, world, fraction, reclining, rig):
    """Solve the knee against an ankle arc with a delayed crossing foot."""
    (i, j, k), outside = indices
    f = fraction
    u = _ease(f)
    if reclining:
        v = _ease(f, 0.06, 0.77) if outside else _ease(f, 0.17, 0.84)
        height = 6 if outside else (-4 if "F_L_Leg" in rig.index else -8)
    else:
        v = _ease(f, 0.29, 0.95) if outside else _ease(f, 0.28, 0.87)
        height = 25 if outside else 2
    step = 4 * v * (1 - v)
    toe0, toe1 = start[k], end[k]
    x = _span(toe0.x, toe1.x, v)
    y = _span(toe0.y, toe1.y, v) + step * height
    hip = world[i]
    a, b = (_span(_distance(start[q], start[z]), _distance(end[q], end[z]), u) for q, z in ((i, j), (j, k)))
    d = max(0.001, hypot(x - hip.x, y - hip.y))
    length = (a * a - b * b + d * d) / (2 * d)
    knee = atan2(y - hip.y, x - hip.x) + acos(max(-1, min(1, length / max(0.01, a))))
    tx, ty = hip.x + cos(knee) * a, hip.y + sin(knee) * a
    for root, child, px, py in ((i, j, tx, ty), (j, k, x, y)):
        part = world[root]
        direction = atan2(py - part.y, px - part.x)

        def bias(pose, root=root, child=child):
            q, r = pose[root], pose[child]
            return _arc(_bearing(q) - atan2(r.y - q.y, r.x - q.x))

        turn = direction + _span(bias(start), bias(end), u) - _bearing(part)
        world[root] = part.rotate(turn)
        world[child] = replace(world[child], x=px, y=py)
    turn = _arc(_bearing(toe1) - _bearing(toe0)) * v
    if outside:
        turn += (0.14 if reclining else -0.18) * step
    world[k] = _affine(toe0, toe1, v, x, y, turn)


class Transfer:
    """One frame of the sit or recline. All positions share the same floor."""

    def __init__(self, renderer, pose):
        self.reclining = pose.depth > SITTING
        if self.reclining:
            self.f = (pose.depth - SITTING) / (LYING - SITTING)
            self.names = ("Sit", "Sleep")
            self.times = pose.sit, pose.sleep
        else:
            self.f = pose.depth / SITTING
            self.names = ("Relax", "Sit")
            self.times = pose.idle, pose.sit
        self.u = _ease(self.f)
        self.clips = [renderer.rest[n] for n in self.names]
        self.floor = [renderer.floors.get(n, renderer.floor) for n in self.names]
        self.lap = renderer.seat == "crimson"

    def source(self, slot=""):
        # Blink near the end of reclining, while the head is already low.
        switch = 0.5
        if self.reclining and slot.startswith(("F_Eye", "F_Sclera")):
            switch = 0.79
        if not self.reclining and slot.startswith("C_"):
            switch = 0.24
        i = int(self.f >= switch)
        return self.clips[i], self.times[i]

    def opacity(self, slot):
        if not self.reclining and slot.startswith("C_"):
            return _ease(self.f, 0.24, 0.76)
        return 1.0

    def drape(self, slot, points):
        if not self.reclining or not slot.startswith(("F_Coat_", "F_Cloak_", "F_Tail", "F_Hair_")):
            return points
        # A hem folds outwards as it meets the floor; keep the waist anchors fixed.
        fold = max(0.0, -min(y for x, y in points))
        if fold <= 0:
            return points
        return [
            (x - 0.66 * fold * (1 - _ease(y, 0, 76)), y + fold * (1 - _ease(y, 0, 76))) for x, y in points
        ]

    def deform(self, slot, key):
        values = []
        for clip, t in zip(self.clips, self.times):
            track = clip.deforms.get((slot, key))
            values.append(track.sample(t, {}) if track else {})
        a, b = values
        if not a and not b:
            return {}
        return {i: _span(a.get(i, 0), b.get(i, 0), self.u) for i in a.keys() | b.keys()}

    def bones(self, rig):
        endpoints = []
        for clip, t, floor in zip(self.clips, self.times, self.floor):
            world = rest_bones(rig, clip, t)
            endpoints.append([Matrix(m.a, m.b, m.c, m.d, m.x, m.y - floor) for m in world])
        start, end = endpoints
        world = []
        u, f = self.u, self.f
        # Lean forward to unload the knees; on the way down let the hips
        # clear the case first. Leave the head and hair a little behind.
        weight = 4 * u * (1 - u)
        pelvis = _ease(f, 0.03, 0.76) if self.reclining else _ease(f, 0.09, 0.74)
        trunk = _ease(f, 0.18, 0.98) if self.reclining else u
        nod = _ease(f, 0.30, 1) if self.reclining else _ease(f, 0.12, 1)
        curl = (-0.12 if self.reclining else -0.19) * weight
        spins = {}
        for name, idx in rig.index.items():
            a, b = start[idx], end[idx]
            parent = rig.parents[idx]
            if self.reclining and name.startswith("F_Weapon"):
                # Both blades rotate away into depth around the back strap.
                # Project the two ends separately to keep them above the floor.
                join = _ease(f, 0.15, 0.93)
                h = 4 * join * (1 - join)
                world.append(
                    Matrix(
                        *(_span(getattr(a, key), getattr(b, key), join) for key in "abcd"),
                        _span(a.x, b.x, join) + h * 22,
                        _span(a.y, b.y, join) + h * 8,
                    )
                )
                continue
            x, y = _span(a.x, b.x, u), _span(a.y, b.y, u)
            delta = _arc(_bearing(b) - _bearing(a))
            bias = spins.get(parent, 0)
            turn = u * delta
            if name == "F_Hip":
                x = _span(a.x, b.x, pelvis) + (27 if self.reclining else -10) * weight
                y = _span(a.y, b.y, pelvis) - (2.5 if self.reclining else 5) * weight
                turn = delta * pelvis
            elif parent >= 0 and name.startswith(("F_", "IK_F_", "C_")):
                x, y = _project(a, b, (start[parent], end[parent], world[parent]), u, 0, 0)
                if name == "F_Waist":
                    bias = curl + (trunk - u) * delta
                elif name in ("F_Neck", "F_Hand", "F_Face"):
                    bias = curl * 0.54 + (nod - u) * delta
                elif name.startswith(("F_Hair_", "F_Cloak_", "F_Coat_", "F_Ear_")):
                    bias *= 0.94
                elif self.reclining and name in ("F_L_Arm", "F_L_Forearm", "F_Arm_L", "F_Forearm_L"):
                    # Plant the near palm behind the hip. Then fold the elbow
                    # toward the head or draw the hand back across the coat.
                    if self.lap:
                        upper = name == "F_L_Arm"
                        reach = _ease(f, 0.15, 0.55)
                        recover = _ease(f, 0.57, 0.82) if upper else _ease(f, 0.54, 0.9)
                        support = -2.02 if upper else -1.78
                        if upper:
                            support -= 0.66 * _ease(f, 0.525, 0.68)
                        angle = _bearing(a)
                        aim = angle + _arc(support - angle) * reach
                        target = aim + _arc(_bearing(b) - aim) * recover
                    else:
                        upper = name == "F_Arm_L"
                        reach = _ease(f, 0.12, 0.55)
                        recover = _ease(f, 0.58, 0.94)
                        support = -2.02 if upper else -1.78
                        angle = _bearing(a)
                        aim = angle + _arc(support - angle) * reach
                        target = _span(aim, _bearing(b), recover)
                        if upper:
                            # In the planted part of the move the elbow bends
                            # behind the wrist as the shoulder drops over it.
                            target -= 0.87 * _ease(f, 0.55, 0.71) * (1 - _ease(f, 0.71, 0.97))
                        else:
                            target += 0.93 * _ease(f, 0.52, 0.71) * (1 - _ease(f, 0.71, 0.96))
                    bias = target - angle - delta * u
                elif name in ("F_Forearm_L2", "F_L_Hand") and self.reclining:
                    bias = -0.31 * weight if not self.lap else bias * 0.78
                elif name.startswith("F_Weapon"):
                    bias = 0
                turn += bias
            spins[idx] = bias
            world.append(_affine(a, b, u, x, y, turn))
        for side, leg in enumerate(_legs(self.lap)):
            indices = tuple(rig.index[k] for k in leg)
            _place_leg((indices, side == 0), start, end, world, f, self.reclining, rig)
            # Carry boot trim on the shin and the toe. Its parent has just been solved.
            parents = set(indices)
            for i in range(indices[0] + 1, len(world)):
                parent = rig.parents[i]
                if parent in parents and i not in parents:
                    a, b = start[i], end[i]
                    x, y = _project(a, b, (start[parent], end[parent], world[parent]), u, 0, 0)
                    turn = _arc(_bearing(world[parent]) - _bearing(start[parent]))
                    relative = _arc(
                        _bearing(b) - _bearing(end[parent]) - _bearing(a) + _bearing(start[parent])
                    )
                    world[i] = _affine(a, b, u, x, y, turn + u * relative)
                    parents.add(i)
        return world


def resolve(renderer, pose):
    """Use the untouched source tracks while seated, asleep or fully upright."""
    for level, key, t in (
        (0.0, "Relax", pose.idle),
        (SITTING, "Sit", pose.sit),
        (LYING, "Sleep", pose.sleep),
    ):
        if abs(pose.depth - level) < 1e-6:
            return renderer.rest[key], t, None, renderer.floors.get(key, renderer.floor)
    blend = Transfer(renderer, pose)
    return *blend.source(), blend, 0.0
