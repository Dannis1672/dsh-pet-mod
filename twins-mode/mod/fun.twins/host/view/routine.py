"""Independent agendas for two pets, with a spatial gate for chance encounters."""

from __future__ import annotations

import random
from dataclasses import dataclass

DAILY = {
    "pocky": "分享百奇",
    "whisper": "说悄悄话",
    "butterfly": "追着蝴蝶看",
    "yawn": "困意传染",
    "meteor": "一起看流星",
}
PLAYFUL = ("chase", "feint", "observe", "evade")


# Seconds within the shared biscuit action, at normal speed.
SHARING_TIME = 8.0
FEET_SET = 1.06
LIFT_HAND = 1.43
PAW_OFFER_TIME = 5.42
RELEASE = 3.86
TURN_POINT = 4.36
WALK_AWAY = 4.98
GRIN_HOLD = 0.48


def case_lift(scales):
    """Only use a step when the height difference is beyond the wrist's easy reach."""
    gap = abs(scales[0] - scales[1])
    # Contact is on a diagonal. Preserve room for the stem above the
    # lower hand, whichever partner uses the case.
    rise, limit = (116, 0.15) if scales[0] > scales[1] else (148, 0.085)
    return round(rise * gap) if gap > limit * max(scales) else 0


def nearby(a, b, *, leaving=False):
    """Opaque edges matter. A pet on a shelf is not beside one on the floor."""
    height = min(a.height(), b.height())
    if height <= 0:
        return False
    gap = max(a.left() - b.right() - 1, b.left() - a.right() - 1, 0)
    vertical = abs(a.bottom() - b.bottom())
    return gap <= max(54, height * 0.46) + (32 if leaving else 0) and vertical <= max(19, height * 0.22) + (
        16 if leaving else 0
    )


@dataclass
class Agenda:
    due: float
    last: str = ""
    direction: int = 0
    steps: int = 0


class Routine:
    """No global dance timer. A meeting must be observed on the same floor."""

    def __init__(self, now, rng=None):
        self.rng = rng or random
        self.history = []
        self.last_play = float("-inf")
        self.first = self.rng.randrange(2)
        self.reset(now, initial=True)

    def reset(self, now, initial=False):
        early = self.rng.uniform(1.9, 3.2) if initial else self.rng.uniform(2.4, 4.4)
        later = early + self.rng.uniform(2.3, 4.1)
        delays = (early, later) if self.first == 0 else (later, early)
        self.plans = [Agenda(now + delay) for delay in delays]
        self.first = 1 - self.first
        self.next_start = now
        self.entered = None
        self.spent = not initial
        self.away_since = now

    def contact(self, now, a, b):
        if not nearby(a, b, leaving=self.entered is not None):
            if self.entered is not None:
                self.away_since = now
            self.entered = None
            self.spent = False
            return False
        if self.entered is None:
            self.entered = now
            self.notice = self.rng.uniform(0.42, 0.91)
        return nearby(a, b)

    def due(self, now, earliest, *, stationary=False):
        """Only spend an encounter once, except when the user pins both pets."""
        if self.entered is None or now < earliest:
            return False
        if self.spent and not stationary:
            return False
        return now - self.entered >= self.notice

    def record(self, now, kind):
        self.spent = True
        if kind in PLAYFUL:
            self.last_play = now
        self.history = [*self.history[-2:], kind]

    def choose(self, now, quiet, lively=()):
        """Prefer a varied everyday conversation. Never chain two play fights."""
        play = [k for k in lively if k not in self.history]
        calm = [k for k in quiet if k not in self.history] or list(quiet)
        if play and now - self.last_play >= 72 and self.rng.random() < 0.28:
            return self.rng.choice(play)
        return self.rng.choice(calm)

    def initiator(self, kind, instigator=0):
        # The outgoing companion usually starts the game. The quieter one
        # more often offers a biscuit stick or notices a distant light.
        if kind == "pocky":
            return 1 - instigator
        preference = {
            "whisper": 0.76,
            "butterfly": 0.67,
            "meteor": 0.33,
            "watch": 0.32,
            "rest": 0.31,
            "nap": 0.31,
            "yawn": 0.44,
            "cheer": 0.68,
        }
        return instigator if self.rng.random() < preference.get(kind, 0.54) else 1 - instigator

    def postpone(self, i, now, delay):
        self.plans[i].due = now + delay

    def propose(self, i, now, *, can_walk, together, lively, choices):
        """Return one action at most. The other actor's animation keeps running."""
        plan = self.plans[i]
        if now < max(plan.due, self.next_start):
            return None
        small = [key for key in choices if key != plan.last and key != self.plans[1 - i].last]
        if can_walk and (
            (together and self.spent)
            or plan.steps == 0
            and not plan.last
            or self.rng.random() < (0.70 if lively else 0.59)
            or not small
        ):
            key = "walk"
        else:
            key = self.rng.choice(small) if small else "idle"
        self.next_start = now + self.rng.uniform(1.15, 2.35)
        plan.last = key
        plan.due = now + self.rng.uniform(3.7, 6.4) * (1 if lively else 1.23)
        return key

    def destination(self, i, now, body, area, other, stride, *, precise, margin=18, envelopes=None):
        """Reserve the other pet's entire path, then choose an achievable stride count."""
        plan = self.plans[i]
        rng = self.rng
        room = {1: area.right() - margin - body.right(), -1: body.left() - area.left() - margin}
        toward = 0
        close = False
        if other is not None and body.top() <= other.bottom() and other.top() <= body.bottom():
            toward = 1 if other.center().x() > body.center().x() else -1
            close = nearby(body, other)
            gap = other.left() - body.right() if toward > 0 else body.left() - other.right()
            room[toward] = min(room[toward], gap - max(16, round(body.height() * 0.14)))
        if envelopes is not None:
            actor, partner = envelopes
            room[1] = min(room[1], area.right() - actor.right() - 6)
            room[-1] = min(room[-1], actor.left() - area.left() - 6)
            if toward and partner is not None:
                gap = partner.left() - actor.right() if toward > 0 else actor.left() - partner.right()
                room[toward] = min(room[toward], gap - 4)
        # Wander at first. If separated for a while, favour the busier part of
        # the same ledge. This can bring them together without warping either pet.
        if close and self.spent:
            direction = -toward
        elif toward and not close and rng.random() < (0.92 if now - self.away_since > 18 else 0.63):
            direction = toward
        elif plan.direction and rng.random() < 0.58:
            direction = plan.direction
        else:
            direction = rng.choice((-1, 1))
        stride = max(1, round(stride))
        count = rng.choice((1, 2, 2, 3, 3, 4)) if precise else 1
        for sign in (direction, -direction):
            available = room[sign]
            if precise:
                distance = min(available, count * stride)
                if sign == toward and 0 < available - distance < 0.85 * stride:
                    distance = available
                if distance < max(10, stride * 0.45):
                    continue
            elif available >= stride:
                distance = stride
            else:
                continue
            plan.steps += 1
            plan.direction = sign
            return sign * distance
        return 0
