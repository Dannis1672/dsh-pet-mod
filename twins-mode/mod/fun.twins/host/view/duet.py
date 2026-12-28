"""Screen-space blocking and timing for two independent, locally supplied rigs."""

from __future__ import annotations

import random
from dataclasses import dataclass, replace
from math import atan2, pi, sin, sqrt

from PySide6.QtCore import QPoint, QRect

from .ground import STANDING, GroundMove, Standing, TurnPlan, paired_turns
from .routine import (
    DAILY,
    GRIN_HOLD,
    PAW_OFFER_TIME,
    SHARING_TIME,
    TURN_POINT,
    WALK_AWAY,
    case_lift,
)

SCENES = {
    "chase": "追逐反扑",
    "feint": "近身过招",
    "observe": "腾跃 · 抬头目送",
    "evade": "腾跃 · 反向滑铲",
    "watch": "背靠背歇脚",
    **DAILY,
}


@dataclass(frozen=True)
class Flight:
    """An impulse between planted push-off and bent-knee landing."""

    start_y: float
    end_y: float
    peak_y: float
    gravity: float
    prep: float = 0.23
    recovery: float = 0.31
    flip: bool = False

    @property
    def ascent(self):
        return sqrt(max(0, 2 * (self.start_y - self.peak_y) / self.gravity))

    @property
    def airborne(self):
        return self.ascent + sqrt(max(0, 2 * (self.end_y - self.peak_y) / self.gravity))

    @property
    def duration(self):
        return self.prep + self.airborne + self.recovery

    def sample(self, elapsed):
        air = self.airborne
        t = elapsed - self.prep
        if t <= 0:
            return 0.0, self.start_y, 0.18 * elapsed / self.prep
        if t >= air:
            return 1.0, self.end_y, 0.78 + 0.22 * min(1, (t - air) / self.recovery)
        u = t / air
        return u, self.peak_y + self.gravity * 0.5 * (t - self.ascent) ** 2, 0.18 + 0.6 * u


@dataclass(frozen=True)
class Footrest:
    """Keep the giver planted when a large height mismatch needs a raised support."""

    start_y: float
    end_y: float

    @property
    def duration(self):
        return 0.55 + min(0.68, abs(self.end_y - self.start_y) / 165)

    def sample(self, seconds):
        t = _clamp(seconds / self.duration, 0, 1)
        u = t * t * (3 - 2 * t)
        return u, self.start_y + (self.end_y - self.start_y) * u, t


@dataclass(frozen=True)
class Slide:
    """A planted crouch, a short push and a longer friction-limited coast."""

    push: float
    travel: float

    @classmethod
    def dodge(cls, flight, distance, scale):
        # The pets pass each other at the apex, even on tall screens.
        travel = min(0.88 * flight.airborne, max(0.84, distance / (175 * scale)))
        halfway = 1 - sqrt(0.60 * 0.5)
        return cls(flight.prep + flight.ascent - halfway * travel, travel)

    def sample(self, elapsed):
        t = (elapsed - self.push) / self.travel
        if t <= 0:
            return 0.0, 0.18 * _clamp(1 + (elapsed - self.push) / 0.25, 0, 1)
        if t >= 1:
            return 1.0, 0.81 + 0.19 * _clamp((elapsed - self.push - self.travel) / 0.28, 0, 1)
        # Integrate a triangular velocity curve. Position and speed are
        # continuous at the end of the push and at both foot plants.
        u = t * t / 0.40 if t < 0.40 else 1 - (1 - t) ** 2 / 0.60
        return u, 0.18 + 0.63 * t


@dataclass(frozen=True)
class Cue:
    name: str
    x: float
    y: float
    facing: int
    flight: Flight | None = None
    ground: GroundMove | None = None
    slide: Slide | None = None
    delay: float = 0.0
    length: float = 0.0
    footrest: Footrest | None = None


@dataclass(frozen=True)
class Pose:
    name: str
    foot: QPoint
    direction: str
    progress: float
    distance: float
    effort: float | Standing
    precise_x: float
    clock: float = 0.0
    extent: float = 0.0
    arriving: bool = False


@dataclass(frozen=True)
class Step:
    actor: int
    floor: int
    height: int

    @property
    def top(self):
        return self.floor - self.height


@dataclass(frozen=True)
class Exit:
    """A delayed departure on the same clock as the handoff."""

    x: float
    start: float
    walk: GroundMove | None
    drop: Flight | Footrest | None

    @property
    def launch(self):
        return self.start + (self.drop.duration if self.drop else 0)

    @property
    def end(self):
        return self.launch + (self.walk.duration if self.walk else 0)


@dataclass(frozen=True)
class Beat:
    start: float
    duration: float
    origins: tuple
    targets: tuple
    accent: str
    leader: int | None = None
    chase_delay: float = 0.0
    speaker: int = 0
    support: Step | None = None
    exits: tuple[Exit, Exit] | None = None
    turns: tuple[TurnPlan, TurnPlan] | None = None


def _clamp(v, low, high):
    return min(max(v, low), high)


class Scene:
    """Choreography with a shared stage and individually timed cues.

    The local horizontal axis points toward the open side of the desktop.
    Positions refer to the foot pivot, never to the transparent window edges.
    """

    def __init__(
        self,
        kind,
        area,
        origins,
        scales,
        initiator=0,
        *,
        spacing=222,
        placed=False,
        rng=None,
        platforms=None,
        facings=None,
    ):
        self.rng = rng if rng is not None else random
        self.area = QRect(area)
        self.placed = placed
        self.platforms = platforms
        self.destination = platforms[1] if platforms else None
        self.crossing = [(0.0, 0.0), (0.0, 0.0)]
        self.round_heads = spacing >= 280
        self.initiator = 1 if kind == "pocky" else initiator
        self.beats = []
        self.duration = 0.0
        self.scale = unit = sum(scales) / 2
        self.scales = tuple(scales)
        largest = max(scales)
        self.edge = round((128 if kind == "observe" else 144) * largest) + 6
        if kind == "pocky" and not self.round_heads:
            # The only wide pose here is the offer, which already has its
            # own reserve behind the giver. Leave the rest of the lane free.
            self.edge = round(128 * largest)
        self.ceil = area.top() + round(260 * largest) + 6
        self.bottom = area.bottom() - max(12, round(8 * largest))
        if placed and any(p.y() >= area.bottom() - 5 for p in origins):
            # A pet on the taskbar edge is already on the floor.
            self.bottom = area.bottom() + 1
        left, right = area.left() + self.edge, area.right() - self.edge
        quiet = kind in DAILY or kind == "watch"
        if self.destination:
            rail = self.destination
            margin = round(37 * largest) + 2
            lo, hi = max(left, rail.left + margin), min(right, rail.right - 1 - margin)
            if not quiet and (hi - lo < 485 * unit or rail.top - self.ceil < 285 * largest):
                # A chase needs overhead clearance and braking distance.
                # Land on the real desktop first instead of inventing a floor.
                self.destination = None
            elif hi - lo < (163 if kind == "pocky" else 180) * unit or rail.top < self.ceil:
                raise ValueError("这段窗口上沿放不下两只，请换一段更宽、上方有空间的窗口")
            else:
                left, right = lo, hi
        if platforms and not self.destination:
            self.bottom = area.bottom() + 1
        self.span = right - left
        if (
            self.span < (160 if self.destination and kind == "pocky" else 180) * unit
            or self.bottom < self.ceil
        ):
            raise ValueError("当前角色尺寸超过屏幕可用范围")
        self.sign = 1 if sum(p.x() for p in origins) <= left + right else -1
        self.start_x = left if self.sign > 0 else right
        self.pos = tuple(((p.x() - self.start_x) * self.sign, p.y()) for p in origins)
        self.side = 1 if self.pos[1][0] >= self.pos[0][0] else -1
        # An unusually small jumper needs a longer takeoff lane in front
        # of tall ears and sword hilts. A taller jump would hang in the air.
        gap = spacing * unit if quiet else max(spacing * unit, 182 * largest)
        self.gap = min(gap, self.span * (0.49 if kind == "observe" else 0.62))
        # Measure the two silhouettes separately so mixed-size companions
        # can stand close without overlapping ears or sitting on one case.
        self.foreground = None
        self.close_pair = not self.round_heads and kind in ("whisper", "watch")
        if self.close_pair:
            a, b = scales
            self.gap = min(self.span, 75 * a + 55 * b if kind == "whisper" else 64 * a + 59 * b)
        floor_limit = self.ceil if quiet else self.ceil + round(305 * largest)
        self.floor = (
            self.bottom
            if kind == "chase"
            else _clamp(max(p.y() for p in origins), floor_limit, self.bottom)
        )
        if kind == "pocky" and not self.round_heads:
            # Meet on the giver's ledge. Do not launch her to adjust a few
            # pixels of window padding or to reach the receiver's altitude.
            self.floor = _clamp(origins[1].y(), self.ceil, self.bottom)
        if platforms:
            self.floor = self.destination.top if self.destination else self.bottom
        self.center = _clamp(sum(p[0] for p in self.pos) / 2, self.gap / 2, self.span - self.gap / 2)
        self.room = self.floor - self.ceil
        if not quiet and self.room < 15 * unit:
            raise ValueError("屏幕上方没有足够的腾跃空间")
        self.compact = self.span < 2.65 * self.gap or self.room < 280 * largest
        if kind == "chase" and self.side < 0 and not self.compact:
            # The partner needs room to vault into the lead and then run.
            runway = min(self.span * 0.26, self.span - 2 * self.gap)
            self.center = min(self.center, self.span - 1.5 * self.gap - runway)
        if kind == "observe":
            # Put the stationary observer between take-off and landing.
            d = self.side if initiator == 0 else -self.side
            middle = _clamp(self.center + d * self.gap / 2, self.gap, self.span - self.gap)
            self.center = middle - d * self.gap / 2
        self._gather(kind)
        if kind == "chase":
            self._chase()
        elif kind == "feint":
            self._feint()
        elif kind in ("observe", "evade"):
            self._hold(1.04, "look", "idle", speaker=initiator)
            self._vault(initiator, kind == "evade")
            self._hold(1.63, "look", "look", speaker=1 - initiator, lag=0.76)
        elif kind == "watch":
            self._watch()
        elif kind in DAILY:
            self._daily(kind)
        else:
            raise ValueError(f"未知互动 {kind}")

        if facings != () and not self.round_heads:
            self._link_headings(facings)

    def _link_headings(self, facings):
        """Mirror the planted stance between actions, never in the air.

        Keep the caller's current facing on entry. The observer already follows
        a vaulting partner with the head and body, so use its actual end side.
        """
        before = None if not facings else tuple(self.sign if f == "right" else -self.sign for f in facings)
        linked = []
        elapsed = 0.0
        for beat in self.beats:
            after = tuple(c.facing for c in beat.targets)
            if before and before != after:
                first = beat.leader if beat.leader is not None else beat.speaker
                plans = paired_turns(before, after, first, brisk=beat.accent in ("sprint", "leap", "tap"))
                duration = max(p.end for p in plans)
                still = tuple(Cue("idle", x, y, d) for (x, y), d in zip(beat.origins, after))
                linked.append(Beat(elapsed, duration, beat.origins, still, "turn", turns=plans))
                elapsed += duration
            # Rebase the time at which gravity changes to the destination rail.
            if beat.accent == "cross":
                for i, cue in enumerate(beat.targets):
                    if cue.flight:
                        start = elapsed + cue.delay + cue.flight.prep
                        self.crossing[i] = (start, start + cue.flight.airborne)
            linked.append(replace(beat, start=elapsed))
            elapsed += beat.duration
            before = list(after)
            for i, cue in enumerate(beat.targets):
                if cue.name == "track":
                    delta = beat.targets[1 - i].x - cue.x
                    if delta:
                        before[i] = 1 if delta > 0 else -1
            before = tuple(before)
        self.beats, self.duration = linked, elapsed

    def _add(
        self,
        seconds,
        a,
        b,
        accent="",
        *,
        leader=None,
        offsets=(0.0, 0.0),
        lengths=(0.0, 0.0),
        paces=(None, None),
        rest=0.0,
        speaker=0,
        support=None,
    ):
        targets = []
        for i, (name, x, facing, lift) in enumerate((a, b)):
            x = _clamp(x, 0, self.span)
            x0, y0 = self.pos[i]
            scale = self.scales[i]
            flight = ground = None
            wait = offsets[i]
            if name == "jump" or lift > 0:
                peak = max(self.ceil, min(y0, self.floor) - lift)
                # Decide once per crossing. Low hops, shelf changes and
                # getting on/off the case are always feet-first.
                flip = (
                    accent == "leap"
                    and not self.round_heads
                    and y0 == self.floor
                    and abs(x - x0) >= 45 * scale
                    and self.floor - peak >= 125 * scale
                    and self.rng.random() < 0.42
                )
                flight = Flight(y0, self.floor, peak, 1500 * scale, flip=flip)
                # Keep the horizontal impulse reasonable when space above the
                # pair is limited or one pet is much smaller than the other.
                if y0 == self.floor and abs(x - x0) > 0:
                    min_air = abs(x - x0) / (395 * max(scale, 0.67 * self.scale))
                    other = (b, a)[i]
                    if other[0] == "slide":
                        length = abs(other[1] - self.pos[1 - i][0])
                        min_air = max(
                            min_air, 0.86, length / (154 * max(self.scales[1 - i], 0.66 * self.scale))
                        )
                    if 0 < flight.airborne < min_air:
                        flight = replace(flight, gravity=8 * (self.floor - peak) / min_air**2)
                if flight.airborne < 0.04:
                    # Very little overhead room: step across rather than teleport.
                    name, flight = "run", None
                else:
                    seconds = max(seconds, flight.duration + wait)
            if accent == "land" and self.beats and self.beats[-1].accent == "sprint":
                # Brake facing along the run. Turn back only after the feet are down.
                facing = self.beats[-1].targets[i].facing
            if name in ("walk", "run", "backstep"):
                distance = abs(x - x0)
                if distance < 1:
                    name = "idle"
                else:
                    pace = paces[i]
                    if name == "backstep":
                        pace = min(76, pace or 76)
                        name = "walk"  # Keep looking at the partner as the gait reverses.
                    else:
                        facing = 1 if x > x0 else -1
                    ground = GroundMove.plan(distance, scale, name == "run", pace=pace)
                    seconds = max(seconds, ground.duration + wait)
            target_y = support.top if support and support.actor == i else self.floor
            targets.append(Cue(name, x, target_y, facing, flight, ground, delay=wait, length=lengths[i]))
        delay = 0.0
        if leader is not None and not all(c.ground for c in targets):
            # A narrow ledge can leave no actual run. Never animate a still boot.
            if not any(c.ground for c in targets):
                return
            leader = None
        if leader is not None:
            # The first runner gets a head start. The pursuer closes some of
            # the gap at speed and the rest while the leader brakes.
            motion = max((c.ground for c in targets), key=lambda m: m.duration)
            delay = min(0.64, motion.duration * 0.47)
            extra = min(0.72 * delay, 0.12 * motion.travel)
            targets = [replace(c, ground=motion) for c in targets]
            targets[leader] = replace(
                targets[leader],
                ground=replace(motion, travel=motion.travel + extra, duration=motion.duration + extra),
            )
            seconds = motion.duration + delay
        for i, cue in enumerate(targets):
            if cue.name == "slide":
                distance = abs(cue.x - self.pos[i][0])
                curve = Slide.dodge(targets[1 - i].flight, distance, max(self.scales[i], 0.66 * self.scale))
                targets[i] = replace(cue, slide=curve)
        seconds += rest
        self.beats.append(
            Beat(self.duration, seconds, self.pos, tuple(targets), accent, leader, delay, speaker, support)
        )
        self.duration += seconds
        self.pos = tuple((c.x, c.y) for c in targets)

    def _hold(
        self,
        seconds,
        first,
        second,
        accent="",
        outward=False,
        *,
        speaker=0,
        lag=0.4,
        lead_time=None,
        reply_time=None,
        support=None,
    ):
        """One initiates, the other waits before turning and answering."""
        a, b = (p[0] for p in self.pos)
        d = (1 if a < b else -1) * (-1 if outward else 1)
        # A brief indication toward the sky or a butterfly needs no step.
        if first == "offer" and accent != "pocky" and speaker == 1 and not self.round_heads:
            first = "indicate"
        actions = [first, second]
        offsets = [0.0, lag]
        lengths = [lead_time or max(0.2, seconds - min(lag * 0.57, 0.62)), reply_time or seconds - lag]
        if speaker:
            actions.reverse()
            offsets.reverse()
            lengths.reverse()
        self._add(
            seconds,
            (actions[0], a, d, 0),
            (actions[1], b, -d, 0),
            accent,
            offsets=offsets,
            lengths=lengths,
            speaker=speaker,
            support=support,
        )

    def _meet(self, desired):
        """Divide the closing distance by the two speeds, leaving room for the exit."""
        d, span = self.side, self.span
        a, b = self.scales
        # Work in receiver-to-giver coordinates, independent of the monitor origin.
        left, right = (x if d > 0 else span - x for x, _ in self.pos)
        close = right - left - desired
        room = span - desired
        run, walk = 248 * a, 76 * b
        if close > 0:
            travel = close * run / (run + walk)
            # Even a short meeting has a visible walking step, followed
            # by the giver's narrower, planted stance for the handoff.
            travel = min(travel, close - min(21 * b, 0.33 * close))
            meeting = left + travel
        else:
            meeting = left + 0.45 * close
        # Reserve a few steps if possible, without making the receiver
        # back away from an approaching partner on a crowded ledge.
        lane = min(306 * self.scale, 0.66 * room)
        upper = min(room, max(room - lane, left + max(0, close) * 0.68))
        meeting = _clamp(meeting, 0, upper)
        # At the very end of a shelf, make only the space needed for the
        # turn and a short follow. Step back facing each other if necessary.
        reserve = min(112 * self.scale, room * 0.55)
        if close > 0:
            reserve = min(reserve, max(23 * max(self.scales), room - left - close * 0.66))
        meeting = min(meeting, room - reserve)
        if not self.round_heads:
            # If the receiver is already within a small step, let the
            # giver alone set the gap. Do not manufacture a tiny extra run.
            if abs(close) <= 26 * self.scale and 0 <= left <= room:
                meeting = left
            meeting = _clamp(round(meeting), 0, room)
        toward = (meeting - left, right - meeting - desired)
        if max(map(abs, toward)) < 1:
            self._add(
                0.26, *[("idle", x, d if i == 0 else -d, 0) for i, (x, _) in enumerate(self.pos)], "met"
            )
            return
        cues = []
        for i, delta in enumerate(toward):
            face = d if i == 0 else -d
            action = ("run" if i == 0 else "walk") if delta > 0 else "backstep"
            cues.append((action, self.pos[i][0] + face * delta, face, 0))
        moving = min(map(abs, toward)) >= 1
        delay = min(0.26, 0.12 + max(0, close) / (2500 * self.scale)) if moving else 0
        # Near a wall let the companion in front clear the shared path.
        offsets = (delay, 0) if toward[1] < 0 else (0, delay)
        self._add(0.32, *cues, "approach", offsets=offsets, paces=(248 if toward[0] > 0 else 95, 76))
        # The last boot is down before the giver starts her presentation step.
        self._add(0.26, *[("idle", x, d if i == 0 else -d, 0) for i, (x, _) in enumerate(self.pos)], "met")

    def _cross_step(self, i, x, *, jump=False, run=False):
        """Move only one actor. The partner keeps its real, independent support."""
        x0, y0 = self.pos[i]
        distance = abs(x - x0)
        if not jump and distance < 1:
            return
        scale = self.scales[i]
        d = 1 if x > x0 else -1 if x < x0 else self.side if i == 0 else -self.side
        cues = [Cue("idle", u, v, self.side if j == 0 else -self.side) for j, (u, v) in enumerate(self.pos)]
        if jump:
            peak = max(
                self.area.top() + round(254 * scale) + 2,
                min(y0, self.floor) - max(42 * scale, min(94 * scale, distance * 0.24)),
            )
            flight = Flight(y0, self.floor, peak, 1560 * scale, prep=0.195, recovery=0.245)
            # A large horizontal gap takes longer. Keep one continuous
            # ballistic arc and an actual landing, never a mid-air run.
            need = max(0.31, distance / (510 * max(scale, 0.77 * self.scale)))
            if flight.airborne < need:
                flight = replace(flight, gravity=max(0.1, flight.gravity * (flight.airborne / need) ** 2))
            cues[i] = Cue("jump", x, self.floor, d, flight=flight)
            duration = flight.duration
            launch = self.duration + flight.prep
            self.crossing[i] = (launch, launch + flight.airborne)
            accent = "cross"
        else:
            walk = GroundMove.plan(distance, scale, run, pace=240 if run else 76)
            cues[i] = Cue("run" if run else "walk", x, y0, d, ground=walk)
            duration = walk.duration
            accent = "runup" if run else "clear"
        self.beats.append(Beat(self.duration, duration, self.pos, tuple(cues), accent))
        self.duration += duration
        self.pos = tuple((cue.x, cue.y) for cue in cues)

    def _join_ledges(self):
        """Run on the source, cross the gap, and meet inside one exposed span."""
        for i, source in enumerate(self.platforms):
            x, y = self.pos[i]
            if source == self.destination and abs(y - self.floor) <= 2:
                continue
            other = 1 - i
            side = self.side if i == 0 else -self.side
            partner = self.pos[other][0]
            gap = min(self.span, max(210 * self.scale, self.gap))
            if (
                self.platforms[other] == self.destination
                and side * (partner - (0 if side > 0 else self.span)) < gap
            ):
                # The giver is right at the near edge. Let her walk to make
                # a clear landing spot before the other pet takes off.
                partner = gap if side > 0 else self.span - gap
                self._cross_step(other, partner)
            limit = _clamp(partner - side * gap, 0, self.span)
            lo, hi = (0, limit) if side > 0 else (limit, self.span)
            # Take the nearest supported spot, with some forward momentum
            # even when the start is vertically underneath the other pet.
            landing = _clamp(x + side * 89 * self.scales[i], lo, hi)
            if abs(landing - x) < 32 * self.scales[i] and hi - lo > 65 * self.scales[i]:
                landing = _clamp(x - side * 55 * self.scales[i], lo, hi)
            if abs(landing - x) > 270 * self.scales[i]:
                a, b = self.area.left() + self.edge, self.area.right() - self.edge
                if source:
                    margin = round(34 * self.scales[i]) + 2
                    a, b = max(a, source.left + margin), min(b, source.right - 1 - margin)
                if a <= b:
                    approach = landing - (1 if landing > x else -1) * 200 * self.scales[i]
                    limits = sorted(((a - self.start_x) * self.sign, (b - self.start_x) * self.sign))
                    start = _clamp(approach, *limits)
                    if min(x, landing) < start < max(x, landing) and abs(x - start) > 25 * self.scales[i]:
                        self._cross_step(i, start, run=True)
            self._cross_step(i, landing, jump=True)

    def _gather(self, kind):
        sharing = kind == "pocky" and not self.round_heads
        if sharing:
            # Keep the exact starting foot positions for the entire wave.
            a, b = self.pos
            cues = (Cue("idle", *a, self.side), Cue("beckon", *b, -self.side, length=1.16))
            self.beats.append(Beat(self.duration, 1.16, self.pos, cues, "beckon", speaker=1))
            self.duration += 1.16
        # A pet dragged onto a higher shelf first lands on the shared floor.
        # It is never translated down the screen in a fixed standing pose.
        threshold = max(18, 20 * self.scale) if sharing else 5
        if self.platforms:
            self._join_ledges()
        elif any(abs(y - self.floor) > threshold for x, y in self.pos):
            land = []
            for i, (x, y) in enumerate(self.pos):
                d = self.side if i == 0 else -self.side
                if sharing and i == 1:
                    land.append(("idle", x, d, 0))
                elif abs(y - self.floor) > threshold:
                    land.append(("jump", x, d, 42 * self.scales[i]))
                else:
                    land.append(("track", x, d, 0))
            offset = 0.52 if all(c[0] == "jump" for c in land) else 0.0
            self._add(0.4, *land, "leap", offsets=(0.0, offset))
        dx = self.side * self.gap * (0.48 if kind == "watch" and self.round_heads else 0.5)
        goals = self.center - dx, self.center + dx
        if kind in DAILY:
            # Converse where they meet. Only the initiator steps closer unless
            # that would put someone off screen.
            distance = abs(self.pos[1][0] - self.pos[0][0])
            desired = self.gap
            if kind == "pocky":
                # The upright face and raised fingertips leave about 32 units
                # of biscuit between them at the meeting point.
                if self.round_heads:
                    desired = 269 * self.scale
                else:
                    a, b = self.scales
                    # Mouth offset + gloved fingertips (including the forward
                    # step) + a short biscuit. The feet need not be level.
                    desired = 41 * a + 105 * b + 14 * max(a, b)
                    if a > b:
                        desired += min(4.5 * a, 10 * (a - b))
                    self.handoff_gap = desired
                    if a < b and case_lift(self.scales) and desired <= self.span:
                        # Keep the taller partner out of the landing arc.
                        desired = min(self.span, desired + 37 * max(a, b))
                if desired > self.span:
                    raise ValueError("当前屏幕上没有足够空间递出百奇，请调小角色尺寸")
                self._meet(desired)
                return
            tolerance = 0.044 if self.round_heads or kind == "whisper" else 0.12
            if desired * (1 - tolerance) <= distance <= desired * (1 + tolerance) and all(
                0 <= x <= self.span for x, y in self.pos
            ):
                return
            fixed = self.pos[1 - self.initiator][0]
            left = _clamp(
                fixed - self.side * desired * (1 - self.initiator),
                max(0, -self.side * desired),
                min(self.span, self.span - self.side * desired),
            )
            goals = left, left + self.side * desired
        cues = []
        for i, (x, y) in enumerate(self.pos):
            delta = goals[i] - x
            direction = self.side if i == 0 else -self.side
            # A small clearance adjustment should not cause two opposite
            # turns. Keep looking at the other pet as the boots ease back.
            if delta * direction < 0 and abs(delta) <= 179 * self.scales[i]:
                name = "backstep"
            else:
                name = "run" if abs(delta) > 250 * self.scales[i] else "walk"
            cues.append((name, goals[i], direction, 0))
        if any(abs(x - goal) > 2 for (x, y), goal in zip(self.pos, goals)):
            # If moving in the same direction, let the one in front clear the way.
            front = self.initiator
            if (goals[0] - self.pos[0][0]) * (goals[1] - self.pos[1][0]) > 0:
                front = int((goals[0] - self.pos[0][0]) * self.side > 0)
            offset = 0.5 if all(abs(x - goal) > 2 for (x, y), goal in zip(self.pos, goals)) else 0.0
            self._add(
                0.36,
                *cues,
                "gather",
                offsets=(offset, 0.0) if front else (0.0, offset),
                paces=tuple(231 if cue[0] == "run" else 86 for cue in cues),
                speaker=front,
            )

    def _chase(self):
        g, end = self.gap, self.span
        a, b = (p[0] for p in self.pos)
        self._hold(2.39, "invite", "invite", "challenge", lag=1.24, lead_time=1.75, reply_time=1.06)
        # If the partner starts on the closed side, she jumps over the
        # challenger first. The observer follows the jump without drifting.
        if a > b:
            self._vault(1, self.compact)
        gap = self.pos[1][0] - self.pos[0][0]
        self._add(0.5, ("run", end - gap, 1, 0), ("run", end, 1, 0), "sprint", leader=1)
        self._hold(1.12, "brake", "brake", "land", speaker=1, lag=0.32)
        # Close the distance on foot, then lunge from a planted stance.
        self._add(0.5, ("walk", end - 0.80 * g, 1, 0), ("idle", end, -1, 0))
        self._hold(1.50, "tag", "brake", "tap", lag=0.54, lead_time=1.22)
        # Recoil out of tapping range so the sword tips and cloak have room
        # on the far side. The feet are stationary during load and recovery.
        self._add(0.5, ("brake", end - g, 1, 18 * self.scales[0]), ("idle", end, -1, 0))
        self._vault(0, True)
        self._hold(1.43, "tag", "brake", "counter", speaker=1, lag=0.51)
        # A low pass on a small screen exchanges positions instead of
        # requiring a second full landing gap behind the observer.
        self._vault(1 if self.compact else 0, self.compact)
        # Roles reversed. The pursuer and the runner have independent strides.
        self._add(0.56, ("run", 0, -1, 0), ("run", g, -1, 0), "sprint", leader=0)
        self._hold(1.19, "brake", "brake", "land", lag=0.34)
        self._hold(1.98, "look", "look", speaker=1, lag=0.92, lead_time=1.14)

    def _feint(self):
        d, g, x = self.side, self.gap, self.center
        self._hold(2.28, "invite", "look", "challenge", lag=1.10, lead_time=1.68)
        self._add(
            0.55, ("walk", x - 0.37 * d * g, d, 0), ("walk", x + 0.37 * d * g, -d, 0), offsets=(0.0, 0.48)
        )
        self._hold(1.50, "tag", "brake", "tap", lag=0.54, lead_time=1.22)
        self._hold(1.46, "tag", "brake", "counter", speaker=1, lag=0.55)
        self._add(
            0.55,
            ("brake", x - 0.5 * d * g, d, 20 * self.scales[0]),
            ("brake", x + 0.5 * d * g, -d, 18 * self.scales[1]),
            offsets=(0.0, 0.33),
        )
        self._vault(1, True)
        self._add(
            0.55, ("walk", x + 0.37 * d * g, -d, 0), ("walk", x - 0.37 * d * g, d, 0), offsets=(0.41, 0.0)
        )
        self._hold(1.76, "tag", "tag", "touch", lag=0.56, lead_time=1.32)
        self._add(
            0.58,
            ("brake", x + 0.5 * d * g, -d, 27 * self.scales[0]),
            ("brake", x - 0.5 * d * g, d, 27 * self.scales[1]),
            "land",
            offsets=(0.26, 0.0),
            speaker=1,
        )
        self._hold(1.88, "look", "look", lag=0.82, lead_time=1.07)

    def _vault(self, jumper, dodge):
        """Jump over a planted observer or swap places with a sliding partner."""
        start, partner = self.pos[jumper][0], self.pos[1 - jumper][0]
        d = 1 if partner > start else -1
        landing = partner if dodge else partner + (partner - start)
        # Clear the other silhouette, independent of monitor height.
        other = self.scales[1 - jumper]
        lift = (183 if dodge else 259) * other + (26 if dodge else 35) * self.scales[jumper]
        jump = ("jump", landing, d, min(self.room, lift))
        reaction = ("slide", start, -d, 0) if dodge else ("track", partner, -d, 0)
        self._add(0.5, *((jump, reaction) if jumper == 0 else (reaction, jump)), "leap")

    def _watch(self):
        self._hold(2.06, "invite", "look", speaker=1, lag=0.88, lead_time=1.06)
        self._hold(1.64, "look", "look", outward=True, speaker=1, lag=0.65)
        self._hold(10.0, "sit", "sit", outward=True, speaker=1, lag=1.37, lead_time=8.73)
        self._hold(1.84, "look", "look", lag=0.73)

    def _step_on_case(self, support, *, up):
        """Bridge a height mismatch without making the giver jump."""
        i = support.actor
        size = self.scales[i]
        ceiling = self.area.top() + round(260 * size) + 6
        peak = max(ceiling, support.top - 42 * size)
        target = support.top if up else support.floor
        cues = [Cue("idle", x, y, self.side if j == 0 else -self.side) for j, (x, y) in enumerate(self.pos)]
        if i == 1:
            flight = Footrest(self.pos[i][1], target)
            cues[i] = replace(cues[i], y=target, footrest=flight)
        else:
            flight = Flight(self.pos[i][1], target, peak, 1500 * size)
            cues[i] = replace(cues[i], name="jump", y=target, flight=flight)
        self.beats.append(
            Beat(
                self.duration,
                flight.duration,
                self.pos,
                tuple(cues),
                "step_up" if up else "step_down",
                support=support,
            )
        )
        self.pos = tuple((c.x, c.y) for c in cues)
        self.duration += flight.duration

    def _walk_to_case(self, support, gap):
        """Keep both feet on the case as the taller partner moves in or backs away."""
        i = support.actor
        side = self.side if i == 0 else -self.side
        fixed = self.pos[i][0]
        end = fixed + side * gap
        distance = gap - abs(self.pos[1 - i][0] - fixed)
        if abs(distance) < 1:
            return
        action = "walk" if distance < 0 else "backstep"
        step = (action, end, -side, 0)
        wait = ("idle", fixed, side, 0)
        self._add(0.5, *((step, wait) if i else (wait, step)), "beside_case", support=support, rest=0.24)

    def _leave_together(self, support):
        """Walk out of the offer while the receiver finishes chewing, then catch up."""
        beat = self.beats[-1]
        d = self.side
        a, b = (x for x, _ in self.pos)
        sa, sb = self.scales
        available = self.span - b if d > 0 else b
        stepping_down = support is not None and support.actor == 1
        # Stepping off a tall case uses part of the head start. Reduce
        # the length of the walk, so the faster partner cannot overtake.
        stride_count = 267 + 43 * sb / sa if stepping_down else 397
        advance = min(available, stride_count * sb)
        gap = abs(b - a)
        # Stop behind the coat and scabbards. The last few steps close
        # the distance; a small desktop shortens both paths proportionally.
        final_gap = min(max(gap, 86 * sa + 131 * sb), gap + advance * 0.55)
        follow = max(0.0, advance + gap - final_gap)
        exits = []
        for i, distance in enumerate((follow, advance)):
            scale = self.scales[i]
            start = SHARING_TIME + GRIN_HOLD if i == 0 else WALK_AWAY
            drop = None
            if support and support.actor == i:
                # Always step off a prop at its original position before moving.
                peak = max(self.area.top() + round(260 * scale) + 6, support.top - 32 * scale)
                drop = (
                    Footrest(support.top, self.floor)
                    if i == 1
                    else Flight(support.top, self.floor, peak, 1500 * scale, prep=0.16, recovery=0.22)
                )
            pace = 261 if i == 0 else 98 if stepping_down else max(70, min(88, distance / (4.35 * scale)))
            move = GroundMove.plan(distance, scale, i == 0, pace=pace) if distance >= 1 else None
            x = (a if i == 0 else b) + d * distance
            exits.append(Exit(x, start, move, drop))
        duration = max(e.end for e in exits) + 0.32
        self.beats[-1] = replace(beat, duration=duration, exits=tuple(exits))
        self.duration = beat.start + duration
        self.pos = tuple((e.x, self.floor) for e in exits)

    def _daily(self, kind):
        a = self.initiator
        b = 1 - a
        if kind == "pocky":
            height = 0 if self.round_heads else case_lift(self.scales)
            support = Step(int(self.scales[1] < self.scales[0]), self.floor, height) if height else None
            if support:
                self._step_on_case(support, up=True)
                if support.actor == 0:
                    self._walk_to_case(support, self.handoff_gap)
            self._hold(
                SHARING_TIME,
                "offer",
                "bite",
                "pocky",
                speaker=a,
                lag=1.15,
                lead_time=PAW_OFFER_TIME if self.round_heads else SHARING_TIME,
                reply_time=6.85,
                support=support,
            )
            if self.round_heads:
                self._hold(1.95, "look", "idle", speaker=1, lead_time=1.52)
            else:
                self._leave_together(support)
        elif kind == "whisper":
            listen, reply = ("listen", "look") if self.round_heads else ("attend", "attend")
            self._hold(3.27, "murmur", listen, "whisper", speaker=a, lag=0.79, lead_time=2.61)
            self._hold(2.55, reply, listen, "question", speaker=b, lag=1.08, lead_time=1.42)
            self._hold(2.40, "murmur", reply, "whisper", speaker=b, lag=1.32, lead_time=1.93)
        elif kind == "butterfly":
            self._hold(4.91, "sky", "sky", "butterfly", speaker=a, lag=1.37, lead_time=3.96)
            self._hold(2.21, "offer", "look", "flutter", speaker=b, lag=0.97, lead_time=2.12)
        elif kind == "yawn":
            self._hold(3.17, "yawn", "listen", "sleepy", speaker=a, lag=1.33, lead_time=2.79)
            self._hold(3.14, "yawn", "look", "sleepy", speaker=b, lag=1.90, lead_time=2.87)
            self._hold(2.58, "stretch", "idle", speaker=a, lead_time=2.48)
        elif kind == "meteor":
            self._hold(1.90, "offer", "listen", speaker=a, lag=0.79, lead_time=1.74)
            self._hold(4.54, "sky", "sky", "meteor", speaker=a, lag=0.84, lead_time=4.34)
            self._hold(2.10, "look", "look", "heart", speaker=b, lag=1.04, lead_time=1.14)

    def _departing(self, beat, i, seconds, cue):
        """Sample the overlapping turn, bite and ground moves in one continuous beat."""
        leave = beat.exits[i]
        if seconds < leave.start:
            if i == 1 and seconds >= TURN_POINT:
                return replace(
                    cue, name="pivot", facing=self.side, delay=TURN_POINT, length=WALK_AWAY - TURN_POINT
                )
            if i == 0 and seconds >= 7.54:
                # Keep the jaw clock unmodified until the last crumb is gone.
                # Spend a little longer in the crooked smile before push-off.
                extra = (seconds - 7.54) * GRIN_HOLD / (SHARING_TIME + GRIN_HOLD - 7.54)
                return replace(cue, delay=cue.delay + extra)
            return cue
        if leave.drop and seconds < leave.launch:
            if isinstance(leave.drop, Footrest):
                return Cue("idle", cue.x, self.floor, self.side, footrest=leave.drop, delay=leave.start)
            return Cue("jump", cue.x, self.floor, self.side, flight=leave.drop, delay=leave.start)
        return Cue(
            ("run" if i == 0 else "walk") if leave.walk else "idle",
            leave.x,
            self.floor,
            self.side,
            ground=leave.walk,
            delay=leave.launch,
        )

    def sample(self, elapsed):
        beat = next((b for b in self.beats if elapsed < b.start + b.duration), self.beats[-1])
        t = _clamp((elapsed - beat.start) / beat.duration, 0, 1)
        poses = []
        for i, cue in enumerate(beat.targets):
            x0, y0 = beat.origins[i]
            if beat.exits:
                cue = self._departing(beat, i, t * beat.duration, cue)
                if t * beat.duration >= beat.exits[i].launch:
                    y0 = self.floor
            progress, effort = t, 1.0
            name, facing = cue.name, cue.facing
            local = t * beat.duration - cue.delay
            waiting = local < 0
            if beat.turns:
                facing = beat.turns[i].direction_at(local)
                name, u, y = "idle", 0.0, y0
            elif waiting:
                name, u, y = "idle", 0.0, y0
            elif cue.footrest:
                u, y, progress = cue.footrest.sample(local)
            elif cue.flight:
                u, y, progress = cue.flight.sample(local)
                if cue.flight.flip:
                    name = "flip"
            elif cue.slide:
                u, progress = cue.slide.sample(local)
                y = self.floor
            else:
                u = t * t * (3 - 2 * t)
                if cue.ground:
                    if beat.leader is not None and i != beat.leader:
                        local -= beat.chase_delay
                    u, effort = cue.ground.sample(local)
                    if effort <= 0:
                        name = "idle"
                        progress = max(0, local - cue.ground.duration) / beat.duration if u else t
                elif cue.length > 0:
                    if local >= cue.length:
                        name = "idle"
                    else:
                        progress = local / cue.length
                y = y0 + (cue.y - y0) * u
            x = self.start_x + self.sign * (x0 + (cue.x - x0) * u)
            if self.placed:
                # The actual viewport knows the opaque silhouette. A handled
                # pet that starts inside the stage margin can walk back in.
                foot = QPoint(round(x), round(y))
            else:
                ceiling = self.ceil
                if beat.support and beat.support.actor == i:
                    ceiling = self.area.top() + round(260 * self.scales[i]) + 6
                foot = QPoint(
                    round(_clamp(x, self.area.left() + self.edge, self.area.right() - self.edge)),
                    round(_clamp(y, ceiling, self.bottom)),
                )
            clock = max(0.0, local)
            if name == "idle":
                effort = STANDING
                # Match the neutral stance on both sides of a wait. A
                # delayed follower breathes, but cannot cycle walking feet.
                start, finish = 0.0, beat.duration
                if beat.turns:
                    finish = 0.0
                elif waiting:
                    finish = cue.delay
                elif cue.ground:
                    launch = cue.delay
                    if beat.leader is not None and beat.leader != i:
                        launch += beat.chase_delay
                    if t * beat.duration < launch:
                        finish = launch
                    else:
                        start = launch + cue.ground.duration
                elif cue.name != "idle":
                    start = cue.delay + cue.length
                length = max(0.001, finish - start)
                part = _clamp((t * beat.duration - start) / length, 0.0, 1.0)
                clock = min(0.78, length * 0.34) * sin(pi * part) ** 2 if finish else 0.0
            poses.append(
                Pose(
                    name,
                    foot,
                    "right" if facing * self.sign > 0 else "left",
                    progress,
                    ((cue.x - x0) * cue.facing if cue.ground else abs(cue.x - x0)) * u,
                    effort,
                    x,
                    clock,
                    (cue.x - x0) * cue.facing if cue.ground else 0.0,
                    cue.ground is not None,
                )
            )
        for i, pose in enumerate(poses):
            if pose.name != "track":
                continue
            target = poses[1 - i]
            dx = target.precise_x - pose.precise_x
            height = max(0, pose.foot.y() - target.foot.y())
            pitch = (atan2(height, max(16 * self.scale, abs(dx))) / (0.50 * pi)) ** 0.70
            # Keep the head tilted up while the jumper crosses the pivot.
            # Only the heading changes side. Both profiles share one pose.
            flight = beat.targets[1 - i].flight
            before = beat.origins[1 - i][0] - beat.origins[i][0]
            after = beat.targets[1 - i].x - beat.targets[i].x
            progress = 0.36 * pitch
            if flight and before * after < 0:
                crossing = flight.prep + flight.airborne * before / (before - after)
                offset = t * beat.duration - crossing
                turn = min(0.22, flight.airborne * 0.19)
                progress += (0.50 - progress) * max(0, 1 - abs(offset) / turn)
                if offset > 0:
                    progress = 1.0 - progress
            poses[i] = replace(
                pose,
                direction="right" if dx > 0 else "left" if dx < 0 else pose.direction,
                progress=progress,
            )
        return poses, beat, t

    def stack(self, actors, beat):
        """Let the native transparent windows occlude each other at full scale.

        Pick a layer once, before contact. The observer or slider stays behind
        the jumper throughout the crossing, including takeoff and landing.
        """
        if self.round_heads:
            return
        if beat.accent in ("leap", "cross") and sum(c.flight is not None for c in beat.targets) == 1:
            front = 0 if beat.targets[0].flight else 1
        elif self.close_pair:
            # In close conversation or a shared rest the scabbards sit
            # behind the other coat, regardless of which side they are on.
            front = 0
        else:
            return
        if front != self.foreground:
            actors[front].raise_()
            self.foreground = front
