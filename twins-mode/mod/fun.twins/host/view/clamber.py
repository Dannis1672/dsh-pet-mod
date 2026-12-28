"""Timing of a missed step, a moving handhold and a two-stage pull-up."""

from __future__ import annotations

from dataclasses import dataclass

CATCH = 0.42
HANG = 0.58
STAND = 1.82


def ease(t, lo=0.0, hi=1.0):
    x = min(1.0, max(0.0, (t - lo) / (hi - lo)))
    return x * x * (3 - 2 * x)


@dataclass(frozen=True, slots=True)
class ClimbPose:
    time: float
    depth: float  # pivot below the top edge, in unscaled renderer pixels
    elapsed: float


@dataclass(slots=True)
class Climb:
    """Hold the very same top edge as it moves. One drag causes one catch."""

    started: float
    y0: float
    last_top: int
    changed: float
    pull: float | None = None

    def advance(self, now, top, floor, scale, can_stand=True):
        elapsed = max(0, now - self.started)
        if top != self.last_top:
            self.last_top = top
            self.changed = now
        if not can_stand:
            self.pull = None
        elif self.pull is None and elapsed >= HANG and now - self.changed >= 0.19:
            self.pull = now
        t = min(HANG, elapsed) if self.pull is None else HANG + now - self.pull
        # A fast upward drag can travel farther than an entire character in
        # one poll. Preserve the old foot for the slip, then meet the moving
        # edge with the leading hand rather than adding that displacement to a fall.
        hang = min(172 * scale, floor - top)
        if t < CATCH:
            slip = self.y0 + min(1.0, scale + 0.25) * 880 * t**2
            # Decelerate into hand contact, keeping the forward reach readable.
            target = top + hang
            if target >= self.y0:
                slip = min(slip, target)
            y = slip + (target - slip) * ease(t, 0.08, CATCH)
        else:
            # Catch -> flex the elbow -> raise a knee -> transfer to the boot.
            load = 5 * scale * (ease(t, CATCH, 0.485) - ease(t, 0.485, HANG))
            pulled = (
                0.47 * ease(t, HANG, 1.025) + 0.26 * ease(t, 0.91, 1.225) + 0.27 * ease(t, 1.135, 1.565)
            )
            y = top + hang * (1 - pulled) + load
        y = round(min(floor, max(top, y)))
        return y, ClimbPose(t, (y - top) / scale, elapsed)
