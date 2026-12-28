"""Load, travel and recover on the final two planted feet."""

from dataclasses import dataclass
from math import ceil


def _span(ratio, running):
    """Continuous number of cycles before rounding to a pair of final landings."""
    return (ratio + 0.14) / 0.88 if running else (ratio - 0.30) / 1.06


def stride_count(ratio, running):
    return max(1, ceil(_span(ratio, running)))


@dataclass(frozen=True, slots=True)
class Standing:
    """Keep the support joints planted during a shared idle or a delayed start."""


STANDING = Standing()


@dataclass(frozen=True, slots=True)
class TurnPlan:
    """Show one planted frame on each side of a single horizontal flip."""

    source: str | int
    target: str | int
    wait: float = 0.0
    duration: float = 0.16

    @property
    def end(self):
        return self.wait + self.duration if self.source != self.target else 0.0

    def direction_at(self, seconds):
        # No interpolated head pose. Keep the whole sprite intact.
        return self.target if seconds >= self.wait + self.duration / 2 else self.source


def paired_turns(sources, targets, first=0, *, brisk=False):
    """Turn only the pets who need to, with the initiator leading."""
    both = all(a != b for a, b in zip(sources, targets))
    return tuple(
        TurnPlan(a, b, 0.17 if both and i != first else 0.0, 0.12 if brisk else 0.16)
        for i, (a, b) in enumerate(zip(sources, targets))
    )


@dataclass(frozen=True)
class GroundMove:
    duration: float
    travel: float
    ramp: float
    prep: float
    settle: float

    @classmethod
    def plan(cls, distance, scale, running, *, pace=None):
        speed = (pace or (302 if running else 100)) * scale
        base = distance / speed
        ramp = min(0.36 if running else 0.40, max(0.16, 0.58 * base))
        # A small adjustment still needs time to transfer weight between
        # two boots. Reduce stride length rather than compressing the cycle.
        minimum = 0.69 if running else 0.84
        # Peak cadence is determined by the *cruise* portion of the eased
        # curve. Adding one last pair of footsteps must not double that rate.
        # The shorter of the two rigs' strides sets a shared upper bound.
        stride = (209 if running else 95) * scale
        # Use the continuous upper envelope of ceil(span). Otherwise a
        # single pixel across a stride boundary can halve the speed.
        budget = max(1.0, 1.0 + _span(distance / stride, running))
        cruise = max(base, (0.54 if running else 0.74) * budget)
        travel = max(minimum, cruise + ramp)
        ramp = max(ramp, min(0.24 * travel, travel - cruise))
        prep, settle = (0.17, 0.36) if running else (0.21, 0.39)
        if base < 0.5:
            u = min(1.0, max(0.0, base / 0.5))
            u = u * u * (3 - 2 * u)
            prep, settle = 0.10 + (prep - 0.10) * u, 0.16 + (settle - 0.16) * u
        return cls(travel + prep + settle, travel, ramp / travel, prep, settle)

    def sample(self, elapsed):
        """Return distance fraction and pose strength, not animation time."""
        if elapsed < self.prep:
            return 0.0, max(0.0, elapsed / self.prep)
        if elapsed >= self.prep + self.travel:
            return 1.0, max(0.0, min(1.0, (self.duration - elapsed) / self.settle))
        t = (elapsed - self.prep) / self.travel
        r = self.ramp
        # Integrate smoothstep velocity so both acceleration and velocity
        # match the adjacent hold or cruise, including on a very short step.
        if t < r:
            q = t / r
            x = r * q**3 * (1 - 0.5 * q) / (1 - r)
        elif t > 1 - r:
            q = (1 - t) / r
            x = 1 - r * q**3 * (1 - 0.5 * q) / (1 - r)
        else:
            x = (t - 0.5 * r) / (1 - r)
        return x, 1.0
