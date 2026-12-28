"""Gravity at the foot pivot, with optional read-only window ledges."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from time import monotonic

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QGuiApplication

from .clamber import STAND, Climb, ease
from .ledges import rail_at, visible_rails


@dataclass(frozen=True, slots=True)
class Ledge:
    handle: int
    top: int


_scan_time = -1.0
_frames = ()


def desktop_frames(now):
    global _scan_time, _frames
    if sys.platform != "win32" or QGuiApplication.platformName() != "windows":
        return ()
    if now < _scan_time or now - _scan_time >= 0.022:
        try:
            from .window_edges import visible_frames

            _frames = visible_frames()
        except (ImportError, OSError, AttributeError):
            _frames = ()
        _scan_time = now
    return _frames


def logical_rects(frames, origin, scale):
    """Windows keeps monitor origins in native coordinates, even for a scaled Qt screen."""
    ox, oy = origin.x(), origin.y()
    for hwnd, x0, y0, x1, y1 in frames:
        yield (
            hwnd,
            ox + round((x0 - ox) / scale),
            oy + round((y0 - oy) / scale),
            ox + round((x1 - ox) / scale),
            oy + round((y1 - oy) / scale),
        )


def screen_rails(screen, now=None):
    frames = desktop_frames(monotonic() if now is None else now)
    if not frames:
        return ()
    rects = logical_rects(frames, screen.geometry().topLeft(), screen.devicePixelRatio())
    return tuple(visible_rails(rects, screen.availableGeometry()))


def _landing(rails, area, x, y, height, radius):
    return min(
        (r for r in rails if r.fits(area, height) and r.top >= y - 1 and r.has_room(x, radius)),
        key=lambda r: r.top,
        default=None,
    )


def landing(frames, area, x, y, height, radius, former=0):
    """Return the first exposed top below the feet, or the work-area floor."""
    rails = tuple(visible_rails(frames, area))
    held = rail_at(rails, former, x, radius) if former else None
    target = (
        held
        if held and held.fits(area, height) and held.top < y
        else _landing(rails, area, x, y, height, radius)
    )
    return Ledge(target.handle, target.top) if target else Ledge(0, area.bottom() + 1)


@dataclass(slots=True)
class Drop:
    y: float
    velocity: float = 0.0

    def advance(self, dt, floor):
        """Analytic free fall at normal frame rates. Sweep to the first crossed edge."""
        dt = min(0.12, max(0.0, dt))
        speed = min(1210.0, self.velocity + 1820 * dt)
        self.y += 0.5 * (speed + self.velocity) * dt
        self.velocity = speed
        if self.y >= floor:
            self.y = float(floor)
            return True
        return False


class Gravity:
    """The timer sleeps on the desktop and only watches a real ledge while perched."""

    def __init__(self, window, enabled):
        self.window = window
        self.enabled = enabled
        self.timer = QTimer(window)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.drop = None
        self.settling = None
        self.rail = None
        self.planted_top = None
        self.climb = None
        self.grip_start = self.grip_x = 0
        self.last = 0.0
        self.screen_name = None
        self.touch_duration = 0.0
        self.aerial = False

    @property
    def busy(self):
        return self.drop is not None or self.settling is not None or self.climb is not None

    @property
    def support(self):
        return self.rail.handle if self.rail else 0

    @property
    def radius(self):
        return max(7, round(15 * self.window.scale))

    def attach(self, rail):
        if rail is None:
            self.planted_top = None
        elif rail.handle != self.support or self.climb is not None or self.planted_top is None:
            self.planted_top = rail.top
        else:
            # Accumulate a slow one-pixel drag instead of continually
            # redefining the start height on every call to the timer.
            self.planted_top = max(self.planted_top, rail.top)
        self.rail = rail

    def allows_step(self, dx):
        return not self.rail or self.rail.has_room(self.window.gravity_foot().x() + dx, self.radius + 2)

    def stop(self, *, settle=False):
        was_busy = self.busy
        self.timer.stop()
        self.drop = None
        self.settling = None
        self.attach(None)
        self.climb = None
        self.screen_name = None
        if settle and was_busy:
            self.window.gravity_finish()

    def _screen(self, point):
        return (
            QGuiApplication.screenAt(point - QPoint(0, 1))
            or self.window.screen()
            or QGuiApplication.primaryScreen()
        )

    def check(self, screen=None):
        """Start from the current pose after a release, a resize, or the end of a scene."""
        if not self.enabled or self.busy or not self.window.isVisible() or self.window.gravity_paused():
            return
        self._update(monotonic(), screen)

    def tick(self):
        if not self.enabled or not self.window.isVisible():
            self.stop()
        elif not self.window.gravity_paused():
            self._update(monotonic())

    def _update(self, now, screen=None):
        w = self.window
        foot = w.gravity_foot()
        if self.settling is not None:
            u = (now - self.settling) / self.touch_duration
            if u < 1.0:
                w.gravity_pose(0.78 + 0.22 * u)
                return
            self.settling = None
            w.gravity_finish()
            self._watch()
            return
        current = screen or self._screen(foot)
        if not current:
            self.stop(settle=True)
            return
        area = current.availableGeometry()
        if self.screen_name != current.name():
            self.screen_name = current.name()
            self.attach(None)
        bounds = w.gravity_bounds()
        # Restrict by opaque content, rather than the edges of Qt's transparent canvas.
        x = foot.x() + max(0, area.left() - bounds.left()) - max(0, bounds.right() - area.right())
        x = max(area.left(), min(area.right(), x))
        size = w.scale
        height = max(round(256 * size), foot.y() - bounds.top())
        ceiling = min(area.bottom() + 1, area.top() + height)
        bottom = area.bottom() + 1
        y = self.drop.y if self.drop else min(bottom, max(ceiling, foot.y()))
        rails = screen_rails(current, now) if self.rail or y < bottom - 1 else ()
        held = rail_at(rails, self.support, x, self.radius) if self.rail else None
        # Use standing clearance while climbing. The hanging body has its
        # own mask, and temporarily extends below the supporting edge.
        clearance = round(256 * size)
        if self.rail:
            # A diagonal drag can carry the edge past the old boot position.
            # Only follow a true translation, never an unrelated exposed piece.
            for part in rails:
                dx = part.left - self.rail.left
                if (
                    part.handle == self.support
                    and dx
                    and abs(part.right - self.rail.right - dx) <= 2
                    and (self.climb is not None or part.top < self.rail.top - 1)
                    and part.has_room(x + dx, self.radius)
                    and abs(dx) < area.width() * 0.4
                ):
                    held = part
                    if self.climb is not None:
                        self.grip_x += dx
                    break
        if held and held.top < area.top() + round(95 * size):
            held = None
        if held and self.climb is None and not self.drop and held.top < self.planted_top - 1:
            self.grip_start = x
            self.grip_x = x + (
                held.left - self.rail.left
                if abs((held.left - self.rail.left) - (held.right - self.rail.right)) <= 2
                else 0
            )
            self.climb = Climb(now, foot.y(), held.top, now)
            self.timer.start(16)
            w.gravity_begin()
        if self.climb is not None:
            room = held and held.fits(area, clearance)
            timed_out = (
                held and not room and held.top == self.climb.last_top and now - self.climb.changed > 0.94
            )
            if held and not timed_out and held.top <= self.climb.last_top + max(35, 68 * size):
                self.attach(held)
                anchor, pose = self.climb.advance(now, held.top, bottom, size, room)
                # Pull slightly inwards at a corner so the gripping hand
                # and both landing boots have a strip of solid support.
                pad = min((held.right - held.left - 1) // 2, round(44 * size))
                low = max(held.left + pad, area.left() + round(112 * size))
                high = min(held.right - 1 - pad, area.right() - round(112 * size))
                if low <= high:
                    self.grip_x = max(low, min(high, self.grip_x))
                x = round(self.grip_start + (self.grip_x - self.grip_start) * ease(pose.time, 0.025, 0.4))
                w.gravity_move(QPoint(x, anchor))
                if pose.time < STAND:
                    w.gravity_climb(pose)
                else:
                    self.climb = None
                    w.gravity_finish()
                    self._watch()
                return
            # The window was closed, covered or dragged out from under the
            # hands. Start a real fall from here, without restoring the old y.
            self.climb = None
            self.attach(None)
            w.gravity_finish()
            y = min(bottom, max(ceiling, foot.y()))
        target = _landing(rails, area, x, y, height, self.radius)
        floor = target.top if target else bottom
        if self.drop is None:
            if floor - y <= 1.0:
                point = QPoint(x, floor)
                changed = point != foot or self.support != (target.handle if target else 0)
                self.attach(target)
                if changed:
                    w.gravity_move(point)
                    w.gravity_save()
                self._watch()
                return
            self.attach(None)
            self.drop = Drop(y)
            self.aerial = floor - y > max(20, round(24 * size))
            self.last = now
            self.timer.start(16)
            w.gravity_begin()
        step = self.drop
        arrived = step.advance(now - self.last, floor)
        self.last = now
        w.gravity_move(QPoint(x, round(step.y)))
        if arrived:
            self.attach(target)
            self.drop = None
            if self.aerial and step.velocity >= 210:
                self.settling = now
                self.touch_duration = min(0.27, 0.15 + step.velocity * 0.0001)
                w.gravity_pose(0.78)
            else:
                w.gravity_finish()
                self._watch()
        elif self.aerial:
            w.gravity_pose(0.45 + 0.26 * min(1.0, step.velocity / 830))

    def _watch(self):
        if self.support:
            self.timer.start(55)
        else:
            self.timer.stop()
