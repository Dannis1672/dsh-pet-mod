"""Small additive pose clips layered in local bone space, before IK."""

from __future__ import annotations

from bisect import bisect_right
from itertools import pairwise

from .gait import Gait
from .life_poses import reach_for_partner


def _tangents(times, values):
    """C1 tangents for a continuous reach. Flat holds and turns remain exact."""
    slopes = [
        tuple((b - a) / (times[i + 1] - times[i]) for a, b in zip(left, right))
        for i, (left, right) in enumerate(pairwise(values))
    ]
    tangents = [(0.0, 0.0, 0.0)]
    for incoming, outgoing in pairwise(slopes):
        # A harmonic mean prevents overshoot at a short key interval.
        tangents.append(
            tuple(2 * a * b / (a + b) if a * b > 0 else 0.0 for a, b in zip(incoming, outgoing))
        )
    tangents.append((0.0, 0.0, 0.0))
    return tangents


class Motion:
    def __init__(self, name, spec, originals, rig):
        if not isinstance(name, str) or not name.strip() or name in originals or not isinstance(spec, dict):
            raise ValueError("叠加动作重名或格式错误")
        self.bite = spec.get("prop") == "bite_stick" and "F_OpenMouth" in rig.index
        self.flip = spec.get("prop") == "tucked_flip"
        self.pivot = spec.get("prop") == "turn_away"
        self.snack = spec.get("prop") == "chocolate_stick"
        self.whisper = spec.get("prop") == "whisper"
        self.source = spec["base"]
        if self.source not in originals:
            raise ValueError(f"动作 {name} 缺少基础动画 {self.source}")
        self.base = originals[self.source]
        self.gait = Gait(spec["gait"], rig, self.base) if "gait" in spec else None
        self.start = float(spec.get("from", 0))
        self.end = float(spec.get("to", self.base.duration))
        self.duration = float(spec.get("duration", self.base.duration))
        if not (
            0.05 <= self.duration <= 60
            and 0 <= self.start <= self.base.duration + 0.001
            and 0 <= self.end <= self.base.duration + 0.001
        ):
            raise ValueError(f"动作 {name} 的时间范围无效")
        # A short, retimed blink can be held through a yawn without
        # freezing the shoulders, ears or hands driven by the gesture.
        self.timing = []
        if "timing" in spec:
            table = spec["timing"]
            if not isinstance(table, list) or not 2 <= len(table) <= 64:
                raise ValueError(f"动作 {name} 的基础动画时间轴无效")
            for point in table:
                if not isinstance(point, list) or len(point) != 2:
                    raise ValueError(f"动作 {name} 的时间点无效")
                phase, at = map(float, point)
                if (
                    not 0 <= phase <= 1
                    or not 0 <= at <= self.base.duration
                    or (self.timing and phase <= self.timing[-1][0])
                ):
                    raise ValueError(f"动作 {name} 的基础动画时间轴越界")
                self.timing.append((phase, at))
            if self.timing[0][0] != 0 or self.timing[-1][0] != 1:
                raise ValueError(f"动作 {name} 缺少时间轴端点")
        self.offsets = {}
        self.tangents = {}
        tracks = spec.get("bones", {})
        if not isinstance(tracks, dict):
            raise TypeError(f"动作 {name} 的骨骼轨道格式错误")
        for bone, keys in tracks.items():
            if bone not in rig.index or not isinstance(keys, list) or not keys or len(keys) > 512:
                raise ValueError(f"动作 {name} 引用无效的骨骼轨道 {bone}")
            times, values = [], []
            for key in keys:
                if not isinstance(key, list) or len(key) not in (2, 4):
                    raise ValueError("姿势关键帧需要进度、角度和可选的横纵偏移")
                t, angle, x, y = map(float, key if len(key) == 4 else [*key, 0, 0])
                if (
                    not 0 <= t <= 1
                    or (times and t <= times[-1])
                    or not all(abs(v) <= 10000 for v in (angle, x, y))
                ):
                    raise ValueError(f"动作 {name} 的关键帧无效")
                times.append(t)
                values.append((angle, x, y))
            self.offsets[bone] = (times, values)
            if spec.get("interpolation") == "monotone":
                self.tangents[bone] = _tangents(times, values)

        adaptive = {"F_Hip", "F_Waist", "F_Hand", "IK_F_Hand_R"}
        self.ear_clearance = 0.0
        self.offer_height = (
            0 if spec.get("prop") == "offer_stick" and adaptive <= self.offsets.keys() else None
        )

    def sample(self, t, effort=1.0):
        progress = min(1.0, max(0.0, t / self.duration))
        offsets = self.gait.sample(progress, effort) if self.gait else {}
        for bone, (times, values) in self.offsets.items():
            i = bisect_right(times, progress)
            if i == 0 or i == len(times):
                offsets[bone] = values[0 if i == 0 else -1]
            else:
                dt = times[i] - times[i - 1]
                u = (progress - times[i - 1]) / dt
                blend = u * u * (3 - 2 * u)
                point = tuple(a + blend * (b - a) for a, b in zip(values[i - 1], values[i]))
                if bone in self.tangents:
                    slopes = self.tangents[bone]
                    point = tuple(
                        p + dt * u * (1 - u) * ((1 - u) * left - u * right)
                        for p, left, right in zip(point, slopes[i - 1], slopes[i])
                    )
                offsets[bone] = point
        if self.offer_height or self.ear_clearance:
            reach_for_partner(offsets, progress, self.offer_height, self.ear_clearance)
        at = self.start + (self.end - self.start) * progress
        if self.timing:
            for (a, x), (b, y) in zip(self.timing, self.timing[1:]):
                if progress <= b:
                    at = x + (y - x) * (progress - a) / (b - a)
                    break
        return self.base, at, offsets
