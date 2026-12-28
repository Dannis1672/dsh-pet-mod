"""A chocolate-dipped biscuit stick, anchored to the actual hand and mouth bones."""

from __future__ import annotations

from math import asin, atan2, ceil, cos, degrees, hypot, pi, sin

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen

from ..routine import LIFT_HAND, PAW_OFFER_TIME, RELEASE, SHARING_TIME, case_lift
from .life_poses import chew_motion
from .motions import Motion


def _unit(x):
    return min(1.0, max(0.0, x))


def _ease(x):
    x = _unit(x)
    return x * x * (3 - 2 * x)


def _mix(a, b, t):
    return a * (1.0 - t) + b * t


def anchors(renderer, name, progress):
    clip = renderer.clips[name]
    t = clip.duration * progress
    if isinstance(clip, Motion):
        bones = renderer.rig.pose(*clip.sample(t))
    else:
        bones = renderer.rig.pose(clip, t)
    index = renderer.rig.index

    def point(bone, x=0, y=0):
        xx, yy = bones[index[bone]].point(x, y)
        return QPointF(
            (xx - renderer.cx) * renderer.xscale,
            (renderer.floors.get(name, renderer.floor) - yy) * renderer.scale,
        )

    if "IK_F_Hand_R" in index and "F_Mouth" in index:
        if "F_R_Hand_II_B" in index:
            if getattr(clip, "offer_height", None) is not None:
                # Local to the index finger, directly under the opposing thumb.
                return point("F_R_Hand_II_B", 5, 4), point("F_Mouth")
            if getattr(clip, "snack", False):
                return point("F_R_Hand_II_B") + QPointF(-4, 1), point("F_Mouth")
        return point("IK_F_Hand_R") + QPointF(-16, 6), point("F_Mouth")
    if "F_R_Hand" in index and "F_OpenMouth" in index:
        return point("F_R_Hand") + QPointF(-7, -3), point("F_OpenMouth", 4.4, 0)
    if "armL" in index and "head" in index:
        return point("armL", 0, -37), point("head", -7, 26)
    return QPointF(-68, -114), QPointF(-17, -145)


def stick(p, handle, tip, scale=1.0):
    """The plain biscuit end stays between the fingers."""
    dx, dy = tip.x() - handle.x(), tip.y() - handle.y()
    length = hypot(dx, dy) / scale
    if length < 1:
        return
    p.save()
    p.translate(handle)
    p.rotate(degrees(atan2(dy, dx)))
    p.scale(scale, scale)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(Qt.BrushStyle.NoBrush)

    def line(a, b, y, width, color):
        pen = QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(a, y), QPointF(b, y))

    # The exposed biscuit is a short golden stem, with a single fine rim
    # around the darker coating. Keep enough contrast on a dark desktop.
    stem = min(6.5, length * 0.28)
    line(-0.85, length, 0, 2.26, "#6e402e")
    line(-0.75, length - 0.35, -0.04, 1.38, "#f4ba68")
    if length > 3.2:
        line(stem, length, 0, 2.38, "#3b2224")
        line(stem + 0.15, length - 0.16, -0.13, 1.48, "#80442d")
        line(stem + 0.35, length - 0.60, -0.53, 0.50, "#ce8b58")
    p.restore()


CONTACT = 3.20
TOSS = 2.43


def aim_offer(model, scales=None):
    """Match the receiver's height, only on the gesture designed for this rig."""
    duet = model.export.manifest.get("duet")
    clips = duet.get("clips") if isinstance(duet, dict) else None
    name = clips.get("offer") if isinstance(clips, dict) else None
    clip = model.clips.get(name) if isinstance(name, str) else None
    if getattr(clip, "offer_height", None) is None:
        return
    # The lip is above the fingers. Account for the direction of the step.
    # A travel case cancels the large part of a difference in stature.
    relative = 0
    clip.ear_clearance = 0.0
    if scales:
        a, b = scales
        # On a high step the nearer ear is at the receiver's fringe.
        clip.ear_clearance = _ease((a / b - 1.67) / 0.26)
        lift = case_lift(scales) * (1 if a > b else -1)
        relative = (a - b - lift / (119 if a > b else 151)) / b
        if not lift:
            relative *= 0.87
    clip.offer_height = round(max(-88, min(48, 163 * relative)))


def handoff(models, poses, scales, first, seconds, meeting=None):
    """The giver holds the biscuit until the other pet has closed its mouth."""

    def world(i, key, contact=False):
        model = models[i]
        pose = poses[i]
        mapping = model.export.manifest.get("duet") or {}
        names = mapping.get("clips", {}) if isinstance(mapping, dict) else {}
        name = names.get(key) if isinstance(names, dict) else None
        if isinstance(name, str) and name in model.clips:
            # Match the displayed bone sample exactly, even at 150% desktop scaling.
            samples = max(1, ceil(model.clips[name].duration * model.fps))
            phase = round(pose.progress * samples) / samples if pose.name == key else 0.0
            if contact:
                cache = model.renderer.__dict__.setdefault("_handoff_references", {})
                duration = (
                    SHARING_TIME
                    if getattr(model.clips[name], "offer_height", None) is not None
                    else PAW_OFFER_TIME
                )
                keyframe = (CONTACT - 1.15) / 6.85 if key == "bite" else CONTACT / duration
                ref = (name, getattr(model.clips[name], "offer_height", None))
                if ref not in cache:
                    cache[ref] = anchors(model.renderer, name, round(keyframe * samples) / samples)
                grip, mouth = cache[ref]
            else:
                grip, mouth = anchors(model.renderer, name, phase)
        else:
            grip, mouth = QPointF(-66, -113), QPointF(-23, -144)
        point = QPointF(grip if key == "offer" else mouth)
        foot = QPointF(pose.foot)
        right = pose.direction == "right"
        if contact and meeting is not None and i == first:
            # Reconstruct the planted grip at contact. The giver can now
            # pivot, leave the case or walk independently of the biscuit.
            gap = abs(meeting[first][0] - meeting[second][0])
            right = poses[second].direction == "left"
            foot = QPointF(round(poses[second].precise_x + (-gap if right else gap)), meeting[first][1])
        if right:
            point.setX(-point.x())
        return foot + scales[i] * point

    second = 1 - first
    grip = world(first, "offer") if seconds <= RELEASE else None
    mouth = world(second, "bite")
    d = 1 if poses[first].foot.x() < poses[second].foot.x() else -1
    size = 0.5 * (scales[first] + scales[second])
    reference = world(second, "bite", True) - world(first, "offer", True)
    natural = hypot(reference.x(), reference.y())
    # Hold a rigid shaft through the entire approach. It meets the open
    # mouth as the two actors finish moving, never growing toward the face.
    tilt = atan2(-reference.y(), abs(reference.x()))
    raised = _ease((seconds - 0.72) / 1.73)
    # Round-headed demo models cannot extend their paws past their cheeks.
    # In that case toss a short stick gently instead of stretching the prop.
    if natural > 48 * max(scales):
        natural = 33 * size
        tilt = 0.55
        if seconds < CONTACT:
            u = _unit((seconds - TOSS) / (CONTACT - TOSS))
            angle = _mix(0.91, tilt, raised)
            vector = QPointF(d * cos(angle), -sin(angle)) * natural
            start = _mix(grip, mouth - vector, u) - QPointF(0, 4 * u * (1 - u) * 16 * size)
            return start, start + vector, size
    elif seconds < CONTACT:
        # The stick points up between the fingers, rolling slightly as
        # the wrist turns, then follows the final line to the open mouth.
        lifted = _mix(0.65, 1.158, _ease((seconds - LIFT_HAND) / 0.94))
        angle = _mix(lifted, tilt, _ease((seconds - 2.37) / 0.72))
        # Guide the tip from below the lip. Allow it to turn about the
        # pinch when the receiver is on a box or the two sizes differ.
        clearance = _ease((CONTACT - seconds) / 0.32) * 2.7 * scales[second]
        ceiling = (grip.y() - mouth.y() - clearance) / max(0.001, natural)
        angle = min(angle, asin(_unit(ceiling)))
        tip = grip + QPointF(d * cos(angle), -sin(angle)) * natural
        return grip, tip, size
    elif seconds <= RELEASE:
        return grip, mouth, size

    # The chocolate end stays at the lip. Rotate about that fixed point
    # instead of interpolating the two endpoints independently.
    drop = max(0, seconds - RELEASE)
    # Let the thumb clear the stem first. The lip remains the pivot even
    # while the head rises. Shortening the lever reduces the motion of its end.
    tilt = _mix(tilt, 0.70, _ease((drop - 0.095) / 0.74))
    _, chew = chew_motion(seconds - 1.15)
    tilt += chew
    length = (
        1.0
        - 0.35 * _ease((seconds - 6.33) / 0.19)
        - 0.41 * _ease((seconds - 6.98) / 0.18)
        - 0.19 * _ease((seconds - 7.32) / 0.16)
    ) * natural
    handle = mouth + QPointF(-d * cos(tilt), sin(tilt)) * length
    return handle, mouth, size


def eat(image, renderer, name, progress, origin):
    """Bring the coated end to the mouth. Each bite removes a short section."""
    if progress < 0.035 or progress > 0.88:
        return
    grip, mouth = anchors(renderer, name, progress)
    grip += origin
    mouth += origin
    # The IK targets bring the glove to one full length and then a short
    # remaining piece from the mouth. Turn the stick without stretching it.
    toward = mouth - grip
    angle = _mix(1.92, atan2(-toward.y(), toward.x()), _ease((progress - 0.07) / 0.24))
    remaining = 1.0 - 0.44 * _ease((progress - 0.365) / 0.056) - 0.5 * _ease((progress - 0.615) / 0.067)
    length = min(33 * remaining, hypot(toward.x(), toward.y()))
    tip = grip + QPointF(cos(angle), -sin(angle)) * length
    opacity = min(_unit((progress - 0.035) / 0.07), 1.0 - _ease((progress - 0.69) / 0.08))
    with QPainter(image) as p:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(opacity)
        stick(p, grip, tip)
        p.setPen(Qt.PenStyle.NoPen)
        for bite in (0.365, 0.615):
            t = (progress - bite) / 0.17
            if 0 < t < 1:
                p.setOpacity(1 - t)
                for i in range(4):
                    p.setBrush(QColor("#ffca69" if i % 2 else "#a36239"))
                    pos = mouth + QPointF(-5 - (6 + i * 3) * t, 20 * t * t - 6 * sin(t * pi) + i * 1.7)
                    p.drawEllipse(pos, 1.0, 1.0)
