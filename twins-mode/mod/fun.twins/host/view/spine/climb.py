"""Solve the leading hand and the opposite boot against a moving window edge."""

from __future__ import annotations

from dataclasses import replace
from math import acos, atan2, cos, hypot, sin

from ..clamber import ease
from .rest import _arc, _bearing, _distance, _legs, _span
from .rig import Matrix


def _carry(child, before, after):
    """Rigid parent delta for a child, after the source animation's IK."""
    a = _bearing(after) - _bearing(before)
    x, y = child.x - before.x, child.y - before.y
    return replace(
        child.rotate(a), x=after.x + x * cos(a) - y * sin(a), y=after.y + x * sin(a) + y * cos(a)
    )


def _chain(rig, base, frame, names, x, y, turn, bend, influence):
    """Pin a wrist/ankle in world space while preserving the two segment lengths."""
    i, j, k = (rig.index[n] for n in names)
    root = frame[i]
    start, mid, end = (base[q] for q in (i, j, k))
    a, b = _distance(start, mid), _distance(mid, end)
    dx, dy = x - root.x, y - root.y
    d = min(a + b, max(abs(a - b) + 0.001, hypot(dx, dy)))
    angle = atan2(dy, dx)
    flex = acos(max(-1, min(1, (a * a + d * d - b * b) / (2 * a * d))))
    target = angle + bend * flex
    # Blend in angle space. Below the ledge the elbow trails the hand;
    # on the last push the palm rolls forward, then the arm comes free.
    phi = atan2(mid.y - start.y, mid.x - start.x)
    theta = atan2(end.y - mid.y, end.x - mid.x)
    second = atan2(dy - sin(target) * a, dx - cos(target) * a)
    first = phi + _arc(target - phi) * influence
    last = theta + _arc(second - theta) * influence
    frame[i] = root.rotate(_bearing(start) + first - phi - _bearing(root))
    frame[j] = replace(mid.rotate(last - theta), x=root.x + a * cos(first), y=root.y + a * sin(first))
    frame[k] = replace(end.rotate(turn), x=frame[j].x + b * cos(last), y=frame[j].y + b * sin(last))
    # Bring along all weighted fingers, boot trim, ribbons and sleeves.
    moved = {i, j, k}
    for n in range(i + 1, len(base)):
        parent = rig.parents[n]
        if parent in moved and n not in moved:
            frame[n] = _carry(base[n], base[parent], frame[parent])
            moved.add(n)


def _arm(lap, side):
    if lap:
        return f"F_{side}_Arm", f"F_{side}_Forearm", f"F_{side}_Hand"
    return f"F_Arm_{side}", f"F_Forearm_{side}", f"F_Forearm_{side}2"


def compatible(renderer):
    if not renderer.rest:
        return False
    lap = renderer.seat == "crimson"
    required = {name for side in ("L", "R") for name in _arm(lap, side)}
    required.add("F_Neck" if lap else "F_Hand")
    return required <= renderer.rig.index.keys()


def solve(renderer, clip, at, pose):
    """Work in unmirrored logical pixels, y positive up from the foot pivot."""
    t, depth = pose.time, pose.depth
    rig = renderer.rig
    lap = renderer.seat == "crimson"
    scale = renderer.scale
    origin = renderer.floors.get("Relax", renderer.floor)
    camera = Matrix(scale, 0, 0, scale, -scale * renderer.cx, -scale * origin)
    inv = Matrix(1 / scale, 0, 0, 1 / scale, renderer.cx, origin)
    base = [camera @ m for m in rig.pose(clip, at)]
    reach = ease(t, 0.02, 0.4)
    load = ease(t, 0.33, 0.50) * (1 - ease(t, 0.50, 0.86))
    pull = ease(t, 0.59, 1.025)
    knee = ease(t, 0.85, 1.23)
    plant = ease(t, 1.07, 1.30)
    stand = ease(t, 1.40, 1.815)
    release = ease(t, 1.17, 1.48)
    left = 1 - stand
    swing = sin(max(0, pose.elapsed - 0.31) * 6.4) * reach * (1 - pull)
    sink = (2.4 * load + 13 * pull + 24 * knee + 3 * plant) * left
    # On a low window the boots touch the desktop during the catch.
    # Bend the legs there instead of allowing them below the taskbar.
    sink = max(sink, min(52, max(0, 108 - depth)) * ease(t, 0.26, 0.42) * (1 - release))
    shift = (3 * reach - 7 * knee + 5.3 * swing) * left
    torso = (0.13 * reach - 0.26 * pull - 0.17 * knee + 0.045 * swing) * left
    head = (0.18 * reach - 0.31 * pull - 0.14 * knee + 0.13 * release) * left
    frame = []
    for name, i in rig.index.items():
        m = base[i]
        parent = rig.parents[i]
        if parent >= 0:
            m = _carry(m, base[parent], frame[parent])
        if name == "F_Hip":
            m = replace(m, x=m.x + shift, y=m.y - sink)
        elif name == "F_Waist":
            m = m.rotate(torso)
        elif name == ("F_Neck" if lap else "F_Hand"):
            m = m.rotate(head - torso)
        elif name in ("F_Tail", "F_Hair", "F_Cloak_L_R"):
            m = m.rotate((-0.14 * reach + 0.18 * swing + 0.25 * pull) * left)
        elif name.startswith(("F_Ear_", "F_L_Ear", "F_R_Ear")):
            m = m.rotate(-0.17 * load + 0.065 * swing)
        elif name.startswith(("F_Weapon_B", "F_Weapon_A_B")) and rig.parents[i] == rig.index.get(
            "F_Coat_M"
        ):
            m = replace(m.rotate(-torso * 0.85), y=m.y + sink * 0.76)
        frame.append(m)
    # The forward arm catches the lip. Keep the other glove down and aft,
    # letting its delayed backswing balance the opposite knee.
    free = _arm(lap, "L")
    shoulder = frame[rig.index[free[0]]]
    release_arm = ease(t, 0.15, 0.54) * (1 - ease(t, 1.34, 1.76))
    trail_x = shoulder.x - 21 - 10 * swing - 14 * pull
    trail_y = shoulder.y - (46 if lap else 38) + 8 * pull + 9 * knee
    _chain(rig, base, frame, free, trail_x, trail_y, -0.66 * release_arm, -1, release_arm)

    arm = _arm(lap, "R")
    weight = ease(t, 0.025, 0.35) * (1 - ease(t, 1.12, 1.45))
    over = ease(t, 0.69, 1.03)
    px, py, curl, roll, grip = (5, -7.6, 2.32, 0.02, 39) if lap else (3, -5.8, 2.4, 0.09, 36)
    turn = _span(curl, roll, over) * weight
    wrist_x = grip - px * cos(turn) + py * sin(turn)
    wrist_y = depth + 1 - px * sin(turn) - py * cos(turn)
    # Reach outward first. The pivot is still falling while the hand
    # approaches the edge; solving against the edge too early points down.
    seek = ease(t, 0.23, 0.405)
    wrist_y = _span(frame[rig.index[arm[0]]].y + 20, wrist_y, seek)
    wrist_x += 15 * (1 - seek)
    _chain(rig, base, frame, arm, wrist_x, wrist_y, turn, -1, weight)

    # The near knee hooks over the edge, the shin folds under, and the heel
    # then lands. The other leg trails until the weight has crossed the lip.
    for i, leg in enumerate(_legs(lap)):
        ankle = base[rig.index[leg[2]]]
        lift = ease(t, 0.09, 0.47)
        if i == 0:
            tuck = ease(t, 0.63, 1.01)
            boot = ease(t, 1.18, 1.38)
            x = ankle.x + (-3 * lift + 9 * tuck + 2 * swing) * (1 - boot)
            hooked = min(ankle.y + 13 * lift + 31 * tuck + 2 * swing, frame[rig.index[leg[0]]].y - 17)
            y = _span(hooked, ankle.y + depth, boot)
            turn = (-0.20 * lift + 0.38 * tuck) * (1 - boot)
        else:
            x = ankle.x + (-5 * lift - 4 * swing - 4 * plant) * left
            y = ankle.y + lift * (4 - 2 * swing + 11 * ease(t, 1.15, 1.4)) * (1 - ease(t, 1.39, 1.64))
            turn = (-0.16 * lift - 0.18 * plant) * (1 - ease(t, 1.4, 1.64))
        _chain(rig, base, frame, leg, x, y, turn, 1, ease(t, 0, 0.18) * (1 - ease(t, 1.69, 1.82)))
    return [inv @ m for m in frame]


def foreground(name):
    return name.startswith(("F_R_Hand", "F_Forearm_R", "F_R_Forearm", "F_R_Fins"))
