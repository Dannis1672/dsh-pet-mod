"""Small hand-drawn props on the existing transparent, click-through overlay."""

from math import cos, pi, sin

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen, QPolygonF

PROPS = ("heart", "whisper", "question", "sleepy", "butterfly", "flutter", "meteor")


def _limit(v):
    return min(1.0, max(0.0, v))


def location(beat, phase, poses, scales, bounds):
    i = beat.speaker
    a, b = poses[i].foot, poses[1 - i].foot
    sign = 1 if a.x() < b.x() else -1
    sa, sb = scales[i], scales[1 - i]
    x, y, scale = a.x(), a.y(), sa
    name = beat.accent
    if name in ("butterfly", "meteor"):
        u = phase * phase * (3 - 2 * phase)
        scale = (sa + sb) / 2
        left = a.x() + sign * 40 * sa
        right = b.x() - sign * 47 * sb
        if name == "butterfly":
            x = left + (right - left) * u + 28 * scale * sign * sin(phase * 4 * pi)
            y = min(a.y() - 257 * sa, b.y() - 257 * sb) - scale * (
                19 + 34 * sin(phase * pi) + 17 * sin(phase * 7 * pi)
            )
        else:
            x = a.x() + (b.x() - a.x()) * (1.7 * u - 0.35)
            y = min(a.y() - 271 * sa, b.y() - 271 * sb) - scale * (62 - 49 * u + 20 * sin(phase * pi))
    elif name == "flutter":
        x += sign * sa * (47 + 36 * sin(phase * 3 * pi) + 52 * phase)
        y -= sa * (276 - 104 * sin(phase * pi) + 85 * phase**4)
    elif name in ("whisper", "question") and abs(a.x() - b.x()) < 87 * (sa + sb):
        # A face-height bubble would hide the listener at close range.
        # Float over the speaker, or just outside the hair on a high shelf.
        scale = min(scales)
        talking = name == "whisper"
        x += (b.x() - a.x()) * (0.35 if talking else 0.12)
        y = min(a.y() - 250 * sa, b.y() - 250 * sb) - (25 + 9 * phase) * scale
        if bounds is not None and y - 22 * scale < bounds.top():
            x = a.x() - sign * 113 * sa
            y = a.y() - (183 + 10 * phase) * sa
        phase = (phase - 0.1) / 0.61 if talking else (phase - 0.18) / 0.56
    elif name == "whisper":
        x = 0.5 * (a.x() + b.x())
        y -= 187 * sa + 20 * sa * (phase - 0.5)
        phase = (phase - 0.1) / 0.61
        scale = min(scales)
    else:
        x += sign * sa * (79 + 12 * phase)
        y -= sa * (210 + 31 * phase)
        phase = (phase - 0.18) / 0.56
    if bounds is not None:
        margin = round(26 * scale)
        x = max(bounds.left() + margin, min(bounds.right() - margin, x))
        y = max(bounds.top() + margin, min(bounds.bottom() - margin, y))
    return x, y, phase, scale, sign


def _spark(p, x, y, size):
    p.setBrush(QColor("#fff7a6"))
    p.setPen(QPen(QColor("#a35443"), 1.3))
    p.drawPolygon(
        QPolygonF(
            [
                QPointF(
                    x + cos(a * pi / 4) * size * (0.32 if a % 2 else 1),
                    y + sin(a * pi / 4) * size * (0.32 if a % 2 else 1.24),
                )
                for a in range(8)
            ]
        )
    )


def paint_prop(p, action, u):
    navy = QColor("#423853")
    cream = QColor("#fff9de")
    coral = QColor("#ff8486")
    round_pen = lambda color, width: QPen(
        color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin
    )
    p.setPen(round_pen(navy, 2.1))
    p.setBrush(cream)
    if action in ("butterfly", "flutter"):
        p.rotate(15 * sin(6 * pi * u))
        flap = 0.26 + 0.74 * abs(sin(pi * u * (19 if action == "butterfly" else 9)))
        for side in (-1, 1):
            p.save()
            p.scale(side * flap, 1)
            p.setBrush(QColor("#6ed8f8"))
            wing = QPainterPath(QPointF(0, 2))
            wing.cubicTo(1, -14, 26, -27, 23, -10)
            wing.cubicTo(20, 1, 11, 6, 0, 2)
            p.drawPath(wing)
            p.setBrush(QColor("#adabff"))
            p.drawEllipse(QPointF(10, 8), 8, 7)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(cream)
            p.drawEllipse(QPointF(15, -8), 3.1, 3.1)
            p.drawEllipse(QPointF(9, 8), 2.2, 2.2)
            p.restore()
            p.drawLine(QPointF(0, -3), QPointF(5 * side, -10))
        p.setBrush(navy)
        p.drawEllipse(QPointF(), 2.7, 9)
    elif action == "meteor":
        p.rotate(17)
        for i in range(3):
            p.setPen(round_pen(QColor(255, 239, 187, 165 + i * 37), 5 - i))
            p.drawLine(QPointF(-62 + i * 17, (i - 1) * 6), QPointF(-6, (i - 1) * 2))
        _spark(p, 0, 0, 15 + 3 * cos(16 * u))
        _spark(p, -45, -8, 5 + 2 * sin(30 * u))
        _spark(p, -27, 12, 7 + 2 * cos(22 * u))
    elif action == "heart":
        p.scale(1 + 0.10 * sin(4 * pi * u), 1 + 0.10 * sin(4 * pi * u))
        p.setBrush(coral)
        q = QPainterPath(QPointF(0, 16))
        q.cubicTo(-41, -10, -12, -25, 0, -10)
        q.cubicTo(13, -25, 41, -10, 0, 16)
        p.drawPath(q)
        p.setPen(round_pen(cream, 3))
        p.drawLine(QPointF(-12, -8), QPointF(-8, -10))
    elif action == "whisper":
        p.drawRoundedRect(QRectF(-31, -18, 62, 30), 14, 14)
        p.drawEllipse(QPointF(-22, 16), 5, 4)
        p.setBrush(navy)
        for i in range(3):
            p.drawEllipse(QPointF(-14 + i * 14, -2 - 3 * max(0, sin(u * pi * 4 - i * 1.12))), 2.6, 2.6)
    elif action == "question":
        p.drawEllipse(QPointF(0, -2), 17, 19)
        p.setPen(round_pen(navy, 3.6))
        q = QPainterPath(QPointF(-6, -8))
        q.cubicTo(-4, -17, 9, -13, 5, -6)
        q.cubicTo(3, -3, 0, -3, 0, 1)
        p.drawPath(q)
        p.drawPoint(QPointF(0, 8))
    elif action == "sleepy":
        for i in range(3):
            p.save()
            p.translate(-14 + i * 14, -i * 16 + 3 * sin(i + 6 * u))
            p.scale(0.67 + i * 0.22, 0.67 + i * 0.22)
            zig = QPolygonF([QPointF(-7, -7), QPointF(7, -7), QPointF(-7, 7), QPointF(7, 7)])
            p.setPen(round_pen(navy, 7))
            p.drawPolyline(zig)
            p.setPen(round_pen(cream, 3))
            p.drawPolyline(zig)
            p.restore()
