"""
Pure QPainter vector icon rendering for StreamVault.
Eliminates all emoji and external icon-font dependencies while providing
crisp, resolution-independent geometric icons across High-DPI displays.
"""

from pathlib import Path
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)


def render_brand_pixmap(size: int = 64) -> QPixmap:
    """Render the StreamVault geometric application mark."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)

    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    pad = size * 0.06
    rect = QRectF(pad, pad, size - 2 * pad, size - 2 * pad)
    radius = size * 0.22

    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, QColor("#0284C7"))
    grad.setColorAt(0.55, QColor("#0369A1"))
    grad.setColorAt(1.0, QColor("#0F172A"))

    p.setPen(QPen(QColor("#38BDF8"), max(1.2, size * 0.035)))
    p.setBrush(grad)
    p.drawRoundedRect(rect, radius, radius)

    # Inner vault chevron + stream bar
    pen_white = QPen(QColor("#F8FAFC"), max(2.0, size * 0.085))
    pen_white.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen_white.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen_white)
    p.setBrush(Qt.BrushStyle.NoBrush)

    cx = size * 0.50
    top_y = size * 0.25
    mid_y = size * 0.58
    wing = size * 0.19

    p.drawLine(QPointF(cx, top_y), QPointF(cx, mid_y))
    arrow = QPainterPath()
    arrow.moveTo(cx - wing, mid_y - wing * 0.65)
    arrow.lineTo(cx, mid_y + size * 0.02)
    arrow.lineTo(cx + wing, mid_y - wing * 0.65)
    p.drawPath(arrow)

    # Base tray line in accent cyan
    pen_accent = QPen(QColor("#38BDF8"), max(2.0, size * 0.075))
    pen_accent.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen_accent)
    tray_y = size * 0.74
    p.drawLine(QPointF(size * 0.27, tray_y), QPointF(size * 0.73, tray_y))

    p.end()
    return pix


def create_app_icon() -> QIcon:
    """Build multi-resolution QIcon for window titlebar and taskbar."""
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(render_brand_pixmap(sz))
    return icon


def export_app_ico(output_path: Path) -> None:
    """Export multi-resolution Windows .ico file for PyInstaller executable packaging."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pix = render_brand_pixmap(256)
    tmp_png = output_path.with_suffix(".png")
    pix.save(str(tmp_png), "PNG")
    try:
        from PIL import Image
        img = Image.open(tmp_png)
        img.save(
            output_path,
            format="ICO",
            sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )
    finally:
        tmp_png.unlink(missing_ok=True)


def make_vector_icon(kind: str, color_hex: str = "#CBD5E1", size: int = 20) -> QIcon:
    """Draw minimal, sharp geometric UI icons without any Unicode emojis."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)

    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    col = QColor(color_hex)
    stroke = max(1.6, size * 0.09)
    pen = QPen(col, stroke)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    s = float(size)

    if kind == "download":
        p.drawLine(QPointF(s * 0.50, s * 0.18), QPointF(s * 0.50, s * 0.64))
        path = QPainterPath()
        path.moveTo(s * 0.30, s * 0.48)
        path.lineTo(s * 0.50, s * 0.68)
        path.lineTo(s * 0.70, s * 0.48)
        p.drawPath(path)
        tray = QPainterPath()
        tray.moveTo(s * 0.20, s * 0.66)
        tray.lineTo(s * 0.20, s * 0.82)
        tray.lineTo(s * 0.80, s * 0.82)
        tray.lineTo(s * 0.80, s * 0.66)
        p.drawPath(tray)

    elif kind == "batch":
        # Stacked layers
        top_poly = QPolygonF([
            QPointF(s * 0.50, s * 0.18),
            QPointF(s * 0.84, s * 0.35),
            QPointF(s * 0.50, s * 0.52),
            QPointF(s * 0.16, s * 0.35),
        ])
        p.drawPolygon(top_poly)
        mid = QPainterPath()
        mid.moveTo(s * 0.16, s * 0.52)
        mid.lineTo(s * 0.50, s * 0.68)
        mid.lineTo(s * 0.84, s * 0.52)
        p.drawPath(mid)
        bot = QPainterPath()
        bot.moveTo(s * 0.16, s * 0.68)
        bot.lineTo(s * 0.50, s * 0.84)
        bot.lineTo(s * 0.84, s * 0.68)
        p.drawPath(bot)

    elif kind == "audio":
        # Precision equalizer waveform bars
        bars = [
            (0.20, 0.38, 0.62),
            (0.35, 0.22, 0.78),
            (0.50, 0.14, 0.86),
            (0.65, 0.28, 0.72),
            (0.80, 0.40, 0.60),
        ]
        for x_f, y1_f, y2_f in bars:
            p.drawLine(QPointF(s * x_f, s * y1_f), QPointF(s * x_f, s * y2_f))

    elif kind == "queue":
        for idx, y_f in enumerate((0.26, 0.50, 0.74)):
            p.drawLine(QPointF(s * 0.18, s * y_f), QPointF(s * 0.24, s * y_f))
            end_x = 0.82 if idx != 2 else 0.66
            p.drawLine(QPointF(s * 0.36, s * y_f), QPointF(s * end_x, s * y_f))

    elif kind == "settings":
        # Horizontal studio faders
        p.drawLine(QPointF(s * 0.18, s * 0.28), QPointF(s * 0.82, s * 0.28))
        p.drawLine(QPointF(s * 0.18, s * 0.52), QPointF(s * 0.82, s * 0.52))
        p.drawLine(QPointF(s * 0.18, s * 0.76), QPointF(s * 0.82, s * 0.76))
        p.setBrush(QColor("#0F1623"))
        p.drawEllipse(QPointF(s * 0.62, s * 0.28), s * 0.09, s * 0.09)
        p.drawEllipse(QPointF(s * 0.36, s * 0.52), s * 0.09, s * 0.09)
        p.drawEllipse(QPointF(s * 0.68, s * 0.76), s * 0.09, s * 0.09)

    elif kind == "folder":
        path = QPainterPath()
        path.moveTo(s * 0.15, s * 0.28)
        path.lineTo(s * 0.40, s * 0.28)
        path.lineTo(s * 0.48, s * 0.38)
        path.lineTo(s * 0.85, s * 0.38)
        path.lineTo(s * 0.85, s * 0.78)
        path.lineTo(s * 0.15, s * 0.78)
        path.closeSubpath()
        p.drawPath(path)

    elif kind == "search":
        p.drawEllipse(QPointF(s * 0.44, s * 0.44), s * 0.23, s * 0.23)
        p.drawLine(QPointF(s * 0.61, s * 0.61), QPointF(s * 0.82, s * 0.82))

    elif kind == "stop":
        p.setBrush(col)
        p.drawRoundedRect(QRectF(s * 0.26, s * 0.26, s * 0.48, s * 0.48), s * 0.08, s * 0.08)

    elif kind == "terminal":
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.20, s * 0.72, s * 0.60), s * 0.08, s * 0.08)
        chev = QPainterPath()
        chev.moveTo(s * 0.28, s * 0.38)
        chev.lineTo(s * 0.42, s * 0.50)
        chev.lineTo(s * 0.28, s * 0.62)
        p.drawPath(chev)
        p.drawLine(QPointF(s * 0.48, s * 0.62), QPointF(s * 0.68, s * 0.62))

    else:
        p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.26, s * 0.26)

    p.end()
    return QIcon(pix)
