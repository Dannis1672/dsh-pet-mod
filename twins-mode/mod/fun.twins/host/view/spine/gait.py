"""Distance-clocked, planted-foot walk and run cycles for two local bipeds."""

from __future__ import annotations

from dataclasses import dataclass
from math import atan2, cos, degrees, hypot, pi, radians, sin, sqrt

from ..ground import stride_count


@dataclass(frozen=True)
class Leg:
    side: str
    joint: str
    ankle: str
    upper: str
    inset: float
    thigh_x: float
    thigh_y: float
    target_x: float
    target_y: float
    reach: float


@dataclass(frozen=True)
class GatheringStep:
    """One finite path, expressed in skeleton units."""

    length: float
    fraction: float
    strength: float
    arriving: bool = False


def _smooth(t):
    u = max(0.0, min(1.0, t))
    return u * u * (3 - 2 * u)


def _foot(phase, stride, stance, clearance):
    """A flat, stationary sole in stance. Recover heel, swing, then place toe.

    The longitudinal derivative is -stride throughout stance, cancelling
    forward body travel. The cubic swing meets the same speed at both ends.
    """
    x = stride * (0.5 * stance - phase)
    if phase <= stance:
        return x, 0.0, 0.0
    u = (phase - stance) / (1 - stance)
    x += stride * u * u * (3 - 2 * u)
    arc = sin(pi * u)
    walking = stance >= 0.5
    lift = clearance * arc**1.5 * (1 + (0.32 if walking else 0.48) * cos(pi * u))
    # Roll off the toe. Let the heel lead the last third of the swing.
    pitch = ((-5 - 20 * sin(2 * pi * u)) if walking else (-12 - 31 * sin(2 * pi * u))) * arc**1.3
    # The toe and heel never swing through the floor.
    y = max(lift, 34 * abs(sin(radians(pitch))))
    return x, y, pitch


class Gait:
    """Two ankle targets and a common pelvis constrained by the shorter leg."""

    def __init__(self, settings, rig, base):
        if not isinstance(settings, dict) or settings.get("pace") not in ("walk", "run"):
            raise ValueError("步态应为 walk 或 run")
        self.run = settings["pace"] == "run"
        self.stride = float(settings.get("stride", 350 if self.run else 180))
        if not 60 <= self.stride <= 420:
            raise ValueError("骨骼步幅应在 60 到 420 之间")
        self.stance = 0.34 if self.run else 0.575
        self.lap = "F_L_Leg_IK" in rig.index
        self.legs = []
        self.rest = {n: m for n, m in zip(rig.index, rig.pose(base, 0))}
        for side in ("R", "L"):
            if self.lap:
                joint, ankle = f"F_{side}_Leg_IK", f"F_{side}_Foot"
                upper, lower = f"F_{side}_Leg", f"F_{side}_Calf"
            else:
                joint, ankle = f"IK_F_Foot_{side}", f"F_Foot_{side}"
                upper, lower = f"F_Thigh_{side}", f"F_Calf_{side}"
            thigh, calf, target = (self.rest[k] for k in (upper, lower, joint))
            reach = hypot(calf.x - thigh.x, calf.y - thigh.y) + rig.specs[rig.index[lower]]["length"]
            # Shift from a wide, three-quarter resting view to narrow
            # tracks in profile. Keep the sockets and IK goals together.
            inset = 0.61 * (self.rest["F_Hip"].x - thigh.x)
            self.legs.append(
                Leg(side, joint, ankle, upper, inset, thigh.x + inset, thigh.y, target.x, target.y, reach)
            )
        self.samples = 96 if self.run else 72
        right = self.legs[0]
        offset = self.stance * 0.5 - (right.target_x - right.thigh_x) / self.stride
        self.first = round(offset * self.samples)

    def frame_at(self, distance, extent, stride_px, effort, *, arriving=False):
        """Choose a planted short transfer or a cyclic stride on the same distance clock."""
        if 0 < abs(extent) < stride_px * 0.5:
            step = GatheringStep(extent * self.stride / stride_px, distance / extent, effort)
            return 0, step, 0.0
        if extent and (arriving or abs(extent) < 1.05 * stride_px):
            return 0, GatheringStep(extent * self.stride / stride_px, distance / extent, effort, True), 0.0
        dx = stride_px / self.samples
        step = round(distance / dx)
        return (step + self.first) % self.samples, effort, (step * dx - distance) * effort

    def _gather(self, step):
        # A full running pose at a gap of a few pixels resembles a kick.
        # Move the trailing boot to its new mark, then bring the other up.
        # The legs share support in a walk, and briefly float in a jog.
        d, u = step.length, min(1.0, max(0.0, step.fraction))
        size = min(1.0, abs(d) / (0.45 * self.stride))
        jog = self.run and size > 0.64
        swing = 0.59 if jog else 0.47
        lead = 1 if d > 0 else -1
        omega = 2 * pi * u * lead
        weight = _smooth(step.strength)
        pose = {}
        if self.lap:
            self._free_arms(pose, omega, cos(omega))
        else:
            self._wrist_targets(pose, omega, cos(omega))
        self._follow_through(pose, omega)
        strength = weight * (0.06 + 0.66 * size) * sin(pi * u) ** 1.35
        pose = {key: tuple(v * strength for v in values) for key, values in pose.items()}
        pelvis = -strength * ((13 if jog else 5) - 2 * cos(2 * omega))
        for leg in self.legs:
            first = (leg.side == "L") == (d > 0)
            q = min(1.0, max(0.0, (u if first else u - 1 + swing) / swing))
            dx = d * (_smooth(q) - u)
            arc = sin(pi * q) ** 1.55
            pitch = -lead * (16 if jog else 9) * sin(2 * pi * q) * arc * size
            lift = (1.5 + size * (26 if jog else 13)) * arc * _smooth(abs(d) / 10)
            pose[leg.joint] = pitch, dx, lift
            span = leg.target_x + dx - leg.thigh_x + leg.inset
            limit = leg.target_y + lift + sqrt(max(0.0, leg.reach**2 - span**2))
            pelvis = min(pelvis, limit - leg.thigh_y)
        pose["F_Hip"] = 0, 0, pelvis
        return pose

    def _arrive(self, step):
        """Fit alternating landings to the route, ending on both idle marks.

        Each boot owns a fixed world position until its next swing. The last
        two positions are the normal resting stance, so the actor cannot take
        a correction step after its body has already stopped.
        """
        d = abs(step.length)
        sign = 1 if step.length > 0 else -1
        u = max(0.0, min(1.0, step.fraction))
        ratio = d / self.stride
        cycles = stride_count(ratio, self.run)
        count = 2 * cycles
        tick = u * count
        over = 0.135 if self.run else -0.028
        gain = _smooth(min(tick, count - tick) / 0.78) * _smooth(step.strength)
        stride_power = min(1.0, d / (cycles * self.stride * 0.74))
        gain *= 0.43 + 0.57 * stride_power
        omega = (tick - 0.28) * pi * sign
        pose = {}
        if self.lap:
            self._free_arms(pose, omega, cos(omega))
        else:
            self._wrist_targets(pose, omega, cos(omega))
        self._follow_through(pose, omega)
        pose = {key: tuple(v * gain for v in val) for key, val in pose.items()}
        pelvis = -gain * ((18 if self.run else 5.4) + 3.8 * cos(2 * omega))
        for leg in self.legs:
            parity = 0 if (leg.side == "L") == (sign > 0) else 1
            j = max(parity, min(count - 2 + parity, parity + 2 * int((tick + over - parity) // 2)))
            begin = max(0, j - over)
            end = min(count, j + 1 + over)
            q = max(0.0, min(1.0, (tick - begin) / (end - begin)))

            def mark(index, leg=leg):
                if index < 0:
                    return 0.0
                if index >= count - 2:
                    return d
                # Intermediate landings are relative to the hip socket, final
                # landings to the neutral ankle offset of the original rig.
                pos = (index + 1.5) * d / count - sign * (leg.target_x - leg.thigh_x)
                return max(0.0, min(d, pos))

            before, after = mark(j - 2), mark(j)
            dx = sign * (before + (after - before) * _smooth(q) - d * u)
            arc = sin(pi * q) ** 1.55
            size = min(1.0, (after - before) / (0.73 * self.stride))
            pitch = -sign * (24 if self.run else 11) * sin(2 * pi * q) * arc * size
            lift = (4 + (44 if self.run else 14) * size) * arc * _smooth((after - before) / 9)
            pose[leg.joint] = pitch, dx, lift
            inset = leg.inset * gain
            pose[leg.upper] = 0, inset, 0
            span = leg.target_x + dx - leg.thigh_x + leg.inset - inset
            pelvis = min(pelvis, leg.target_y + lift + sqrt(max(0.0, leg.reach**2 - span**2)) - leg.thigh_y)
        pose["F_Hip"] = 0, 0, pelvis
        return pose

    def _balance(self, step, pose):
        """Shift weight into the first step and let the shoulders settle last.

        Both ankle targets are untouched. No walking frame or foot lift is
        allowed while the root is stationary during loading and recovery.
        """
        length = abs(step.length) / self.stride
        sign = 1 if step.length >= 0 else -1
        u = min(1.0, max(0.0, step.fraction))
        depth = min(0.32, 0.26 / max(0.01, length))
        start = 1 - _smooth(u / depth)
        finish = _smooth((u - 1 + depth) / depth)
        strength = _smooth(step.strength) * _smooth(length / 0.54)
        if not strength or not (start or finish):
            return pose
        load = (start + finish) * strength
        transfer = (start - 0.65 * finish) * strength * sign

        def add(joint, a, x=0.0, y=0.0):
            r, dx, dy = pose.get(joint, (0, 0, 0))
            pose[joint] = r + a, dx + x, dy + y

        add("F_Hip", 0, (3 if self.run else 1.7) * transfer, -(8.2 if self.run else 3.5) * load)
        add("F_Waist", -(6.5 if self.run else 2.9) * transfer)
        add("F_Neck" if self.lap else "F_Hand", (5 if self.run else 2.2) * transfer)
        add("F_Tail", -(14 if self.run else 7) * load)
        add("F_Tail2", 5 * transfer)
        for ear in ("F_L_Ear", "F_R_Ear") if self.lap else ("F_Ear_L", "F_Ear_R"):
            add(ear, 3.1 * transfer)
        if self.lap:
            add("F_L_Arm", 7 * transfer)
            add("F_R_Arm", -6 * transfer)
        else:
            add("IK_F_Hand_L", -3 * transfer, -4 * transfer, 2 * load)
            add("IK_F_Hand_R", 3 * transfer, 4 * transfer, 2 * load)
        return pose

    def sample(self, phase, effort=1.0):
        if isinstance(effort, GatheringStep):
            pose = self._arrive(effort) if effort.arriving else self._gather(effort)
            return self._balance(effort, pose)
        phase %= 1
        omega = 2 * pi * phase
        wave = cos(omega - (0.26 if self.run else 0.16))
        step = phase % 0.5
        if self.run:
            if step <= self.stance:
                # Loading the leg lowers the centre of mass. At toe-off the
                # same vertical speed carries the hips through a short flight.
                dy = -17 - 12 * sin(pi * step / self.stance)
            else:
                air = (step - self.stance) / (0.5 - self.stance)
                dy = -17 + 17.8 * air * (1 - air)
        else:
            dy = -6.35 - 2.55 * cos(2 * omega - 0.32)
        pose = {}
        for i, leg in enumerate(self.legs):
            p = (phase + 0.5 * i) % 1
            clearance = 59 if self.run else 18.5 if self.lap else 17
            dx, lift, angle = _foot(p, self.stride, self.stance, clearance)
            pose[leg.upper] = 0, leg.inset, 0
            # A small inward track keeps the two knees in separate lanes.
            if i == 0:
                # Start over the same right ankle as the neutral stance.
                dx += (
                    leg.target_x
                    - leg.thigh_x
                    - self.stride * (0.5 * self.stance - self.first / self.samples)
                )
            height = sqrt(max(0, (leg.reach - 0.6) ** 2 - dx**2))
            dy = min(dy, leg.target_y + lift + height - leg.thigh_y)
            pose[leg.joint] = angle, leg.thigh_x + dx - leg.target_x, lift
        pose["F_Hip"] = 0, 0, dy
        if self.lap:
            self._free_arms(pose, omega, wave)
        else:
            self._wrist_targets(pose, omega, wave)
        self._follow_through(pose, omega)
        if effort < 1:
            weight = effort * effort * (3 - 2 * effort)
            legs = sorted(self.legs, key=lambda l: pose[l.joint][2])
            ankles = {l.joint: pose[l.joint] for l in legs}
            pose = {name: tuple(v * weight for v in values) for name, values in pose.items()}
            pelvis = dy * weight
            # During recovery the free leg lands first, taking the body's
            # weight before the support foot steps back to neutral. Neither
            # foot is dragged sideways while its sole touches the ground.
            fixed = abs(ankles[legs[0].joint][1]) < 0.1
            for i, leg in enumerate(legs):
                # At launch the stance ankle is already on its mark.
                # Use the entire loading time to raise the free boot.
                mix = weight if fixed else _smooth((effort - 0.5 * i) * 2)
                angle, x, y = ankles[leg.joint]
                swing = max(0, min((25 if self.run else 14) - y * 0.45, abs(x) * 0.46)) * sin(pi * mix)
                x, y = x * mix, y * mix + swing
                pose[leg.joint] = angle * mix, x, y
                span = leg.target_x + x - leg.thigh_x + leg.inset * (1 - weight)
                upper = leg.target_y + y + sqrt(max(0, leg.reach**2 - span**2))
                pelvis = min(pelvis, upper - leg.thigh_y)
            pose["F_Hip"] = 0, 0, pelvis
        return pose

    def _follow_through(self, pose, omega):
        # Root to tip phase lag on the existing segmented hair, tail and coat.
        # The first link takes the airflow bias, the tips trail the next step.
        strength = 1 if self.run else 0.35
        chains = [
            (("F_Tail3", "F_Tail4"), 3, 6, 2.15),
        ]
        if self.lap:
            chains.extend(
                [
                    (("F_Cloak_Bc2", "F_Cloak_Bc3", "F_Cloak_Bc4"), -24, 5.5, 1.4),
                    (("F_Cloak_Bc6", "F_Cloak_Bc7"), -15, 4, 1.35),
                    (("F_Cloak_Bc9", "F_Cloak_Ba"), -21, 4.5, 1.1),
                    (("F_Back_Hair", "F_Back_Hair2", "F_Back_Hair3"), -11, 3.8, 1.72),
                ]
            )
        else:
            chains.extend(
                [
                    (("F_Coat_L", "F_Coat_L2", "F_Coat_L3"), -8, 3.5, 1.3),
                    (("F_Coat_L_II", "F_Coat_L_II2"), -7, 3, 1.4),
                    (("F_Hair_H", "F_Hair_H2"), -12, 3.6, 1.3),
                    (("F_Hair_I", "F_Hair_I2"), -11, 4.4, 1.6),
                    (("F_Hair_J", "F_Hair_J2"), -10, 3.1, 1.9),
                    (("F_Hair_K", "F_Hair_K2"), -16, 3.8, 1.8),
                ]
            )
        for joints, bias, size, shift in chains:
            for j, bone in enumerate(joints):
                if bone in self.rest:
                    sway = size * sin(2 * omega - shift - 0.58 * j)
                    pose[bone] = strength * (sway + (bias if j == 0 else 0)), 0, 0

    def _free_arms(self, pose, omega, wave):
        run = self.run
        # Pitch from the hips, then partly counter-rotate the neck so the
        # gaze stays on the route. The stride gain eases both back to rest.
        lean = -22 + 1.6 * sin(2 * omega - 0.38) if run else -3.2 + 0.95 * sin(2 * omega - 0.3)
        pose["F_Waist"] = lean, 0, 0
        pose["F_Neck"] = (
            -lean * (0.62 if run else 0.84)
            + (4 if run else 4.6)
            + (1.2 if run else 0.86) * sin(2 * omega - 0.93),
            0,
            0,
        )
        # Opposing arm and leg swings. The forearms stay flexed while the
        # upper arms pass behind the body, rather than pointing ahead.
        for side, sign in (("L", 1), ("R", -1)):
            arm, forearm, hand = (f"F_{side}_{part}" for part in ("Arm", "Forearm", "Hand"))

            def heading(key):
                m = self.rest[key]
                return degrees(atan2(m.b, m.a))

            forward = sign * wave
            pitch = (-107 if run else -103) + (42 if run else 21) * forward
            elbow = (72 if run else 25) + (12 if run else 5) * sign * cos(omega - 0.72)
            pose[arm] = pitch - heading(arm) - lean, 0, 0
            pose[forearm] = elbow - (heading(forearm) - heading(arm)), 0, 0
            pose[hand] = -8 - 5 * sign * sin(omega - 0.36), 0, 0
        pose["F_Tail"] = (-53 if run else -26) + 7 * sin(2 * omega - 1.5), 0, 0
        pose["F_Tail2"] = 8 * sin(2 * omega - 2.2), 0, 0
        pose["F_L_Ear"] = 4 + 5 * sin(2 * omega - 0.92), 0, 0
        pose["F_R_Ear"] = 3 + 4 * sin(2 * omega - 1.38), 0, 0

    def _wrist_targets(self, pose, omega, wave):
        run = self.run
        lean = -20 + 1.5 * sin(2 * omega) if run else -1.8 + 0.74 * sin(2 * omega - 0.3)
        pose["F_Waist"] = lean, 0, 0
        pose["F_Hand"] = (
            -lean * (0.58 if run else 0.65) + (1.1 if run else 0.55) * sin(2 * omega - 0.74),
            0,
            0,
        )
        waist = self.rest["F_Waist"]
        a = radians(lean)
        for side, sign in (("L", 1), ("R", -1)):
            joint = f"IK_F_Hand_{side}"
            shoulder = self.rest[f"F_Arm_{side}"]
            target = self.rest[joint]
            sx, sy = shoulder.x - waist.x, shoulder.y - waist.y
            x = waist.x + sx * cos(a) - sy * sin(a)
            y = waist.y + sx * sin(a) + sy * cos(a)
            upper = radians((-113 if run else -106) + (37 if run else 17) * wave * sign)
            fore = upper + radians((72 if run else 28) + sign * (8 if run else 4) * cos(omega - 0.52))
            x += 36 * cos(upper) + 37 * cos(fore)
            y += 36 * sin(upper) + 37 * sin(fore)
            pose[joint] = 12 * sign * wave, x - target.x, y - target.y
        pose["F_Tail"] = (-41 if run else -20) + 5 * sin(2 * omega - 1.4), 0, 0
        pose["F_Tail2"] = 6 * sin(2 * omega - 2.3), 0, 0
        pose["F_Ear_R"] = 3 * sin(2 * omega - 0.9), 0, 0
        pose["F_Ear_L"] = 4 * sin(2 * omega - 1.27), 0, 0
