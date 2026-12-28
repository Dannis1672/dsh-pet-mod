"""Small click-through accents. No opaque full-screen animation window."""

from __future__ import annotations

from math import cos, pi, sin

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from .routine import LIFT_HAND, SHARING_TIME
from .spine.biscuit import handoff, stick
from .spine.seat import draw_steps
from .trinkets import PROPS, location, paint_prop


class Accent(QWidget):
    def __init__(self, slot):
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setWindowTitle("双生 · 动作点缀")
        self.slot = slot
        self.color = QColor("#ff8162" if slot == 0 else "#70caff")
        self.state = None

    def cue(self, beat, t, poses, scales, area=None, models=()):
        action = beat.accent
        i = self.slot
        pose = poses[i]
        scale = scales[i]
        x, y = pose.foot.x(), pose.foot.y()
        sign = 1 if pose.direction == "right" else -1
        if i == 0 and beat.support:
            step = beat.support
            who = step.actor
            foot = poses[who].foot
            height = step.height
            shown = height
            if who == 1:
                shown = max(0, min(height, step.floor - foot.y()))
            elif beat.exits:
                leave = beat.exits[who]
                flight = leave.drop
                air = beat.duration * t - leave.start - flight.prep
                travel = min(1.0, max(0.0, 1 - air / flight.airborne))
                shown = min(step.floor - foot.y(), round(height * travel * travel * (3 - 2 * travel)))
            elif action in ("step_up", "step_down"):
                flight = beat.targets[who].flight
                air = beat.duration * t - flight.prep
                # Slide the case in underneath the feet and out after takeoff.
                travel = (
                    air / max(0.01, flight.ascent) if action == "step_up" else 1 - air / flight.airborne
                )
                travel = max(0.0, min(1.0, travel))
                shown = min(step.floor - foot.y(), round(height * travel * travel * (3 - 2 * travel)))
            if shown < 1:
                self.hide()
                return
            width = round(max((118 if who else 100) * scales[who], min(100, 0.5 * height)))
            offset = 7 * scales[who] if who else min(0.0, 51 * scales[who] - width / 2)
            # Turning around must never move the case under the planted foot.
            right = (poses[0].foot.x() < poses[1].foot.x()) != bool(who)
            center = foot.x() + (offset if right else -offset)
            self.setFixedSize(width + 6, height + 3)
            self.move(round(center - width / 2) - 3, step.top - 1)
            self.state = "case", shown, height, (who, width)
            if not self.isVisible():
                self.show()
            self.update()
            return
        if action == "pocky" and i == beat.speaker and models:
            elapsed = beat.duration * t
            reveal = LIFT_HAND + 0.12 if beat.targets[i].length == SHARING_TIME else 0.22
            if reveal < elapsed < 7.53:
                grip, lip, size = handoff(
                    models, poses, scales, i, elapsed, beat.origins if beat.exits else None
                )
                corner = QPointF(
                    min(grip.x(), lip.x()) - 16 * size, min(grip.y(), lip.y()) - 16 * size
                ).toPoint()
                self.setFixedSize(
                    max(2, round(abs(grip.x() - lip.x()) + size * 32)),
                    max(2, round(abs(grip.y() - lip.y()) + size * 32)),
                )
                self.move(corner)
                fade = min(1.0, (elapsed - reveal) / 0.21, (7.53 - elapsed) / 0.19)
                self.state = action, fade, size, (grip - QPointF(corner), lip - QPointF(corner))
                if not self.isVisible():
                    self.show()
                self.update()
            else:
                self.hide()
            return
        if action in PROPS and i == beat.speaker:
            x, y, phase, scale, sign = location(beat, t, poses, scales, area)
        elif action == "challenge" and i == beat.speaker:
            phase = (pose.progress - 0.19) * 1.8 if pose.name == "invite" else 0.0
            x += 78 * scale * sign
            y -= 224 * scale
        elif action in ("tap", "counter", "touch") and i == int(action == "counter"):
            phase = (
                (pose.progress - (0.59 if action == "touch" else 0.44)) * 2.6 if pose.name == "tag" else 0.0
            )
            x = 0.5 * (x + poses[1 - i].foot.x()) if action == "touch" else x + 95 * scale * sign
            y -= 136 * scale
        elif (action == "sprint" and pose.name == "run" and pose.effort >= 0.99) or (
            action == "leap" and pose.name == "jump" and 0.18 < pose.progress < 0.78
        ):
            phase = (pose.progress - 0.18) / 0.6 if action == "leap" else t
            x -= 109 * scale * sign
            y -= 104 * scale
        elif action == "leap" and pose.name == "slide":
            action = "skid"
            phase = (pose.progress - 0.18) / 0.67
            x -= 59 * scale * sign
            y -= 4 * scale
        elif action == "land":
            phase = (t * beat.duration - beat.targets[i].delay) * 1.8
            y -= 8 * scale
        else:
            self.hide()
            return
        if not 0 < phase < 1:
            self.hide()
            return
        self.state = action, phase, scale, sign
        extent = max(32, round(164 * scale))
        self.setFixedSize(extent, extent)
        self.move(round(x - extent / 2), round(y - extent / 2))
        if not self.isVisible():
            self.show()
        self.update()

    def paintEvent(self, event):
        if not self.state:
            return
        action, u, scale, sign = self.state
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            if action == "case":
                who, width = sign
                height = scale
                p.translate(self.width() / 2, 1 + height - u)
                draw_steps(p, who, width, height)
                return
            if action == "pocky":
                p.setOpacity(u)
                stick(p, *sign, scale=scale)
                return
            p.translate(self.width() / 2, self.height() / 2)
            p.scale(scale * sign, scale)
            p.setOpacity(min(1, 6 * u, 5 * (1 - u)))
            if action in PROPS:
                paint_prop(p, action, u)
            elif action in ("sprint", "leap"):
                if action == "leap":
                    p.rotate((u - 0.5) * 105)
                p.setPen(Qt.PenStyle.NoPen)
                for i, y in enumerate((-25, -8, 13, 25)):
                    progress = (u * (5 if action == "sprint" else 2) + i * 0.37) % 1
                    x = 36 - 45 * progress
                    length = (32 + 26 * (i % 2)) * sin(progress * pi)
                    p.setBrush(self.color if i in (0, 2) else QColor("#fff5de"))
                    p.drawPolygon(
                        QPolygonF([QPointF(x, y - 2), QPointF(x - length, y + 3), QPointF(x, y + 1.6)])
                    )
            elif action == "skid":
                p.setPen(Qt.PenStyle.NoPen)
                for i in range(7):
                    t = (1.65 * u + 0.38 * i) % 1
                    rad = (4 + i % 3) * sin(pi * t) ** 0.5
                    p.setBrush(QColor(255, 241, 219, round(202 * (1 - t))))
                    p.drawEllipse(
                        QPointF(18 - 86 * t, -sin(pi * t) * (5 + i * 1.9)),
                        rad * 1.65,
                        rad * 0.88,
                    )
                p.setPen(QPen(self.color, 1.8))
                p.drawLine(QPointF(-46 + 28 * u, -2), QPointF(28, -2))
            elif action == "land":
                p.setPen(Qt.PenStyle.NoPen)
                for i in range(6):
                    r = (7.5 + 2 * (i % 3)) * (1 - u)
                    p.setBrush(QColor(255, 239, 214, 205))
                    p.drawEllipse(
                        QPointF((1 if i % 2 else -1) * (28 + (28 + i * 4) * u), -sin(pi * u) * (6 + i * 4)),
                        r,
                        r * 0.76,
                    )
            else:
                p.rotate(-10 + u * 19)
                p.setPen(QPen(QColor("#402a3d"), 2.0))
                for i, (x, y, size) in enumerate(((0, 0, 21), (25, -19, 10), (-16, -24, 7))):
                    size *= sin(pi * u) ** 0.5
                    path = QPainterPath()
                    for k in range(8):
                        r = size * (0.31 if k % 2 else 1)
                        point = QPointF(x + r * cos(k * pi / 4), y + r * 1.2 * sin(k * pi / 4))
                        if k:
                            path.lineTo(point)
                        else:
                            path.moveTo(point)
                    path.closeSubpath()
                    p.setBrush(QColor("#ffe786") if i == 0 else self.color)
                    p.drawPath(path)
