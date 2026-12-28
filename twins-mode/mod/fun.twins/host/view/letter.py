"""A small, non-focusable envelope in flight between two pets."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget


class Letter(QWidget):
    def __init__(self):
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
        self.setFixedSize(100, 96)
        self.setWindowTitle("双生 · 星星邮递")
        self.progress = 0.0
        self.direction = 1

    def fly(self, start, end, area, t):
        self.progress = max(0.0, min(1.0, t))
        self.direction = 1 if start.x() <= end.x() else -1
        x = start.x() + self.progress * (end.x() - start.x())
        y = start.y() + self.progress * (end.y() - start.y())
        rise = min(102.0, abs(start.x() - end.x()) * 0.24 + 40, max(0, y - area.top() - 28))
        y -= 4 * self.progress * (1 - self.progress) * rise
        self.move(round(x - 50), round(y - 48))
        if not self.isVisible():
            self.show()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.translate(50, 48)
            t = self.progress
            f = min(1, t * 6, (1 - t) * 6)
            p.scale(f, f)
            p.rotate((t - 0.5) * 58 * self.direction)
            for x, y, r in [(-27, -6, 4), (-35, 6, 3), (-42, -4, 2)]:
                p.setBrush(QColor("#ffdc68"))
                p.setPen(QPen(QColor("#764050"), 1))
                p.drawPolygon(
                    QPolygonF(
                        [
                            QPointF(
                                x * self.direction + r * math.cos(i * math.pi / 4) * (0.5 if i % 2 else 1),
                                y + r * math.sin(i * math.pi / 4) * (0.5 if i % 2 else 1),
                            )
                            for i in range(8)
                        ]
                    )
                )
            p.setPen(QPen(QColor("#492e47"), 2.3))
            p.setBrush(QColor("#ffdd97"))
            p.drawRoundedRect(QRectF(-17, -12, 34, 24), 4, 4)
            p.drawLine(-15, 10, -4, 0)
            p.drawLine(15, 10, 4, 0)
            flap = QPainterPath(QPointF(-16, -10))
            flap.quadTo(0, 10, 16, -10)
            flap.closeSubpath()
            p.fillPath(flap, QColor("#fff6df"))
            p.drawPath(flap)
            p.setBrush(QColor("#f06968"))
            p.drawEllipse(QPointF(0, 1), 4.6, 4.6)
            p.setPen(QPen(QColor("#ffd1a5"), 1.7))
            p.drawPoint(-1, 0)
        finally:
            p.end()
