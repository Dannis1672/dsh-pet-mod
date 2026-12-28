"""Visible sections of an application's top edge, in Qt logical screen coordinates."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Rail:
    handle: int
    left: int
    top: int
    right: int  # half open

    def has_room(self, x, radius):
        return self.left <= x - radius and x + radius < self.right

    def fits(self, area, height):
        return area.top() + height <= self.top <= area.bottom()


def visible_rails(frames, area):
    """Front-to-back clipping. A foreground window can split one shelf into two."""
    covers = []
    for hwnd, x0, y0, x1, y1 in frames:
        left, right = max(area.left(), x0), min(area.right() + 1, x1)
        if left >= right or y1 <= area.top() or y0 > area.bottom():
            continue
        if y0 >= area.top() and x1 - x0 >= 80 and y1 - y0 >= 44:
            spans = [(left, right)]
            for x, y, r, b in covers:
                if not y <= y0 < b:
                    continue
                parts = []
                for a, z in spans:
                    if a < x:
                        parts.append((a, min(x, z)))
                    if z > r:
                        parts.append((max(a, r), z))
                spans = parts
                if not spans:
                    break
            for a, z in spans:
                yield Rail(hwnd, a, y0, z)
        covers.append((left, y0, right, y1))


def rail_at(rails, handle, x, radius):
    return next((r for r in rails if r.handle == handle and r.has_room(x, radius)), None)


def platform_pair(windows):
    """Use the exact section beneath the giver, even if both windows have identical tops."""
    if not any(w.gravity.enabled and w.gravity.rail for w in windows):
        return None
    return tuple(w.gravity.rail if w.gravity.enabled else None for w in windows)


def keep_on_stage(windows, scene, elapsed, screen):
    """Watch the takeoff ledge until liftoff, then only the destination ledge.

    The normal gravity timers pause while a duet owns the feet. If support
    moves, leave the scene so gravity can catch the edge or resume falling.
    """
    from .gravity import screen_rails

    source = scene.platforms if scene else platform_pair(windows)
    if not source:
        return True
    target = scene.destination if scene else None
    rails = screen_rails(screen)
    if target and not any(
        r.handle == target.handle
        and r.top == target.top
        and r.left <= target.left
        and r.right >= target.right
        for r in rails
    ):
        return False
    for i, w in enumerate(windows):
        g = w.gravity
        if not g.enabled:
            continue
        start, end = scene.crossing[i] if scene else (float("inf"), float("inf"))
        if start < elapsed < end:
            g.attach(None)
            continue
        rail = target if elapsed >= end else source[i]
        # At the first frame of touchdown the Qt window still displays the
        # previous in-air pose. Its new pivot will be drawn just after this call.
        first_contact = end > start and elapsed >= end and g.rail != rail
        if rail is not None and not first_contact:
            live = rail_at(rails, rail.handle, w.gravity_foot().x(), g.radius)
            if not live or live.top != rail.top:
                return False
        g.attach(rail)
        g.screen_name = screen.name()
    return True
