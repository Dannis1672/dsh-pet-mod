"""Small optional travel cases under the two furniture-relative sitting poses."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPen

from .. import catalog


def draw_case(p, style, height):
    p.save()
    p.setRenderHint(p.RenderHint.Antialiasing)
    p.translate(catalog.CANVAS_W / 2, catalog.FEET_Y)
    unit = height / 248
    p.scale(unit, unit)
    if style == "crimson":
        edge, leather, ribbon = "#2a202b", "#794449", "#c74744"
        top, center = -66, -7
    else:
        edge, leather, ribbon = "#151a2a", "#424967", "#516fbd"
        top, center = -63, -10
    p.translate(center, 0)
    p.setPen(QPen(QColor(edge), 2.4))
    panel = QLinearGradient(0, top, 0, 0)
    panel.setColorAt(0, QColor(leather))
    panel.setColorAt(1, QColor(edge).lighter(130))
    p.setBrush(panel)
    p.drawRoundedRect(QRectF(-56, top, 112, -top - 3), 6, 6)
    p.setBrush(QColor(leather))
    p.drawRoundedRect(QRectF(-57, top, 114, 15), 4, 4)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(244, 209, 161, 120))
    p.drawRoundedRect(QRectF(-54, top + 2, 108, 1.8), 1, 1)
    for x in (-38, 38):
        p.setBrush(QColor(edge))
        p.drawRect(QRectF(x - 6, top + 1, 12, -top - 5))
        p.setBrush(QColor(ribbon))
        p.drawRect(QRectF(x - 4, top + 1, 8, -top - 6))
        p.setPen(QPen(QColor(edge), 1.5))
        p.setBrush(QColor("#c19a69"))
        p.drawRoundedRect(QRectF(x - 7, top + 12, 14, 12), 2, 2)
        p.setBrush(QColor("#524135"))
        p.drawRect(QRectF(x - 3, top + 15, 6, 5))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(edge))
        p.drawRoundedRect(QRectF(x - 8, -6, 16, 6), 2, 2)
    p.setBrush(QColor("#b3966e"))
    p.drawRoundedRect(QRectF(-17, top + 26, 34, 9), 3, 3)
    p.setBrush(QColor(edge))
    p.drawRoundedRect(QRectF(-13, top + 28, 26, 8), 3, 3)
    p.restore()


def draw_steps(p, index, width, height):
    """Reuse the sitting case. Keep the handles in proportion when stacked."""
    layers = max(1, round(height / (0.56 * width)))
    style, shift, depth = ("crimson", 7, 66) if index == 0 else ("indigo", 10, 63)
    for layer in range(layers):
        p.save()
        p.translate(0, height * (layer + 1) / layers)
        p.scale(width / 116, height / (layers * depth))
        p.translate(-catalog.CANVAS_W / 2 + shift, -catalog.FEET_Y)
        draw_case(p, style, 248)
        p.restore()
