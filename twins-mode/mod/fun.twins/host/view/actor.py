"""One transparent, hit-tested window with a local foot pivot."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QBitmap, QGuiApplication, QImage, QPainter, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from .catalog import CANVAS_H, CANVAS_W, FEET_Y
from .gravity import Gravity
from .ground import STANDING, GroundMove, TurnPlan
from .spine.rest import RestAction, RestPose
from .spine.turning import mirror


@dataclass
class Motion:
    name: str
    started: float
    origin: QPoint
    turn: TurnPlan
    delta: int = 0
    walk: GroundMove | None = None
    tempo: float = 1.0


class Actor(QWidget):
    def __init__(self, session, index, role):
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("双生 · " + role.name)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.session = session
        self.index = index
        self.role = role
        self.pressed = None
        self.dragging = False
        self.gravity = Gravity(self, session.options.gravity)
        self.direction = "right" if not index else "left"
        self.image = QImage()
        self._key = None
        self.rest_pose = self.rest_source = None
        self.motion = None
        self.action = "idle"
        self.idle_since = session.now() - (1.39 if index else 0.07)
        self.apply()
        self.frame("idle", 0, self.direction)

    def apply(self):
        opts = self.session.options
        self.scale = opts.sizes[self.index]
        self.speed = opts.speeds[self.index]
        self.locked = opts.locks[self.index]
        self.gravity.enabled = opts.gravity
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, opts.on_top)
        self.setFixedSize(round(CANVAS_W * self.scale), round(CANVAS_H * self.scale))
        self.pivot = QPoint(self.width() // 2, round(FEET_Y * self.scale))
        self.standing_pad = 0
        self._key = None

    @property
    def foot(self):
        return self.pos() + self.pivot

    def screen_at_foot(self):
        return (
            QGuiApplication.screenAt(self.foot - QPoint(0, 1))
            or self.screen()
            or QGuiApplication.primaryScreen()
        )

    def body(self):
        return self.mask().boundingRect().translated(self.pos())

    def envelope(self):
        # Reserve room for turning, a lifted arm and the full tail sweep.
        rect = self.body()
        center = self.foot.x()
        radius = max(
            round((147 if self.role.small else 120) * self.scale),
            center - rect.left(),
            rect.right() - center,
        )
        rect.setLeft(center - radius)
        rect.setRight(center + radius)
        if self.motion and self.motion.walk:
            dx = self.motion.origin.x() + self.motion.delta - center
            rect = rect.united(rect.translated(dx, 0))
        return rect

    def plant(self, point, area=None):
        point = QPoint(point)
        if area is not None:
            rect = self.mask().boundingRect().translated(-self.pivot)
            point.setX(max(area.left() - rect.left(), min(area.right() - rect.right(), point.x())))
            point.setY(max(area.top() - rect.top(), min(area.bottom() - rect.bottom(), point.y())))
        if point != self.foot:
            self.move(point - self.pivot)

    def frame(
        self,
        action,
        phase,
        direction,
        effort=1.0,
        distance=None,
        precise=None,
        foot=None,
        extent=0.0,
        arriving=False,
    ):
        model = self.role.model
        name = self.role.actions[action]
        clip = model.clips[name]
        steps = max(1, math.ceil(clip.duration * model.fps))
        gait = getattr(clip, "gait", None)
        if gait is not None and distance is not None:
            steps = gait.samples
            index, effort, offset = gait.frame_at(
                distance, extent, model.distances[name] * self.scale, effort, arriving=arriving
            )
            if precise is not None and foot is not None and abs(precise - foot.x()) <= 1:
                foot = QPoint(foot)
                foot.setX(round(precise + offset * (1 if direction == "right" else -1)))
        else:
            index = max(0, min(steps, round(phase * steps)))
            if effort is not STANDING:
                effort = 1.0
        self.action = action
        self.direction = direction
        at = clip.duration * index / steps
        if isinstance(clip, RestAction):
            self.rest_pose = clip.sample(at, self.rest_source)
        elif name == model.idle:
            self.rest_pose = RestPose(idle=0.0 if effort is STANDING else at)
        else:
            self.rest_pose = None
        key = name, index, effort, direction
        if key != self._key:
            rest = self.rest_pose if isinstance(clip, RestAction) and self.rest_source else None
            image = model.frame(name, index, at, effort, rest)
            mask = self._paint_frame(image, direction)
            if self.role.small and action == "idle":
                # The bundled pets have a narrow contact shadow below their
                # foot origin. Do not repeatedly drop them through that padding.
                self.standing_pad = max(0, mask.boundingRect().bottom() + 1 - self.pivot.y())
            self._key = key
        if foot is not None:
            self.plant(foot)

    def _paint_frame(self, image, direction):
        scaled = image.scaled(
            self.size(),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        if direction == "right":
            scaled = mirror(scaled)
        mask = QRegion(QBitmap.fromImage(scaled.createMaskFromColor(0, Qt.MaskMode.MaskInColor)))
        if mask.isEmpty():
            raise ValueError("动作画面不可见，请检查模型贴图")
        self.setMask(mask)
        self.image = scaled
        self.update()
        return mask

    def pose(self, pose, duration):
        phase = pose.progress
        gait = getattr(self.role.clip(pose.name), "gait", None)
        self.rest_source = None
        if pose.name == "idle" or (pose.name == "sit" and not self.role.model.renderer.rest):
            phase = pose.clock / self.role.duration(pose.name) % 1
        elif pose.name in ("walk", "run") and not gait:
            phase = pose.distance / (self.role.model.stride * self.scale) % 1
        self.frame(
            pose.name,
            phase,
            pose.direction,
            pose.effort,
            pose.distance,
            pose.precise_x,
            pose.foot,
            pose.extent,
            pose.arriving,
        )

    def turn_to(self, direction):
        target = direction or self.direction
        if not self.role.model.renderer.can_turn:
            return TurnPlan(target, target)
        return TurnPlan(self.direction, target)

    def play(self, name, now, dx=0, *, facing=None):
        self.rest_source = self.rest_pose if name in ("sit", "sleep") else None
        if self.rest_source is not None:
            self._key = None
        walk = GroundMove.plan(abs(dx), self.scale, name == "run") if dx else None
        if dx:
            facing = "right" if dx > 0 else "left"
        if name == "idle" and (self.action != "idle" or (self._key and self._key[2] is STANDING)):
            self.idle_since = now
        turn = self.turn_to(facing)
        if not turn.end:
            self.direction = turn.target
        self.motion = Motion(name, now, self.foot, turn, dx, walk)
        self.update_solo(now)

    def update_solo(self, now):
        state = self.motion
        if state is None:
            return
        elapsed = max(0.0, now - state.started) * self.speed * state.tempo
        if state.turn.end:
            if elapsed < state.turn.end:
                heading = state.turn.direction_at(elapsed)
                self.frame("idle", 0, heading, STANDING, foot=state.origin)
                self.action = state.name
                return
            self.direction = state.turn.target
            elapsed -= state.turn.end
        duration = state.walk.duration if state.walk else self.role.duration(state.name)
        if state.name == "idle":
            elapsed = max(0.0, now - self.idle_since) * self.speed * (0.94 if self.index else 1.01)
        if elapsed >= duration and state.name not in ("idle", "drag"):
            if state.walk:
                self.plant(state.origin + QPoint(state.delta, 0))
            self.play("idle", now)
            return
        if state.walk:
            u, effort = state.walk.sample(elapsed)
            x = state.origin.x() + state.delta * u
            self.frame(
                state.name,
                u,
                self.direction,
                effort,
                abs(state.delta) * u,
                x,
                QPoint(round(x), state.origin.y()),
                abs(state.delta),
                arriving=True,
            )
        else:
            waiting = state.name == "idle" and getattr(self.session, "busy", False)
            self.frame(state.name, (elapsed / duration) % 1.0, self.direction, STANDING if waiting else 1.0)
        self.plant(self.foot, self.screen_at_foot().availableGeometry())

    def gravity_paused(self):
        return not self.session.active or self.session.busy or self.dragging or self.pressed is not None

    def gravity_foot(self):
        return self.foot + QPoint(0, self.standing_pad)

    def gravity_bounds(self):
        return self.body()

    def gravity_move(self, point):
        self.plant(point - QPoint(0, self.standing_pad))

    def gravity_begin(self):
        self.motion = None
        self.rest_source = None

    def gravity_pose(self, phase):
        self.frame("jump" if self.role.dedicated else "idle", phase, self.direction)

    def gravity_climb(self, pose):
        image = self.role.model.renderer.climb_frame(pose)
        if image is None:
            self.gravity_pose(0.48 if pose.time < 1.15 else 0.86)
            return
        self._key = None
        self.action = "climb"
        self._paint_frame(image, self.direction)

    def gravity_save(self):
        self.session.save()

    def gravity_finish(self):
        self.play("idle", self.session.now())
        self.gravity_save()

    def paintEvent(self, _event):
        with QPainter(self) as painter:
            painter.drawImage(0, 0, self.image)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pressed = event.globalPosition().toPoint()
            self.session.interrupt(self.index)
            self.gravity.stop(settle=True)
            self.down = self.foot
            self.dragging = False
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()

    def mouseMoveEvent(self, event):
        if self.pressed is None:
            return
        point = event.globalPosition().toPoint()
        delta = point - self.pressed
        if not self.dragging and delta.manhattanLength() < QApplication.startDragDistance():
            return
        if not self.dragging:
            self.dragging = True
            if self.role.model.groups["drag"]:
                self.play("drag", self.session.now())
        screen = QGuiApplication.screenAt(point) or self.screen_at_foot()
        self.plant(self.down + delta, screen.availableGeometry())

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self.pressed is None:
            return
        dragged = self.dragging
        self.pressed, self.dragging = None, False
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if dragged:
            self.play("idle", self.session.now())
            self.gravity.check(QGuiApplication.screenAt(event.globalPosition().toPoint()))
            if not self.gravity.busy:
                self.session.save()
        else:
            self.session.click(self.index)
            self.gravity.check()

    def contextMenuEvent(self, event):
        self.session.menu(self.index, event.globalPos())
        event.accept()

    def closeEvent(self, event):
        event.accept()
        if self.session.active:
            self.session.hide()
