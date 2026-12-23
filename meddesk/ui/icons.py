"""Draw the icons in the color that is needed. The files are in icons/."""
from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from meddesk.ui.theme import ICON_FOLDER

SHARPNESS = 2  # pixels per point, so icons stay sharp on a Retina screen


def empty_picture(width: int, height: int) -> QPixmap:
    picture = QPixmap(width * SHARPNESS, height * SHARPNESS)
    picture.fill(Qt.GlobalColor.transparent)
    picture.setDevicePixelRatio(SHARPNESS)
    return picture


def draw_icon(painter: QPainter, name: str, color: str, area: QRectF) -> None:
    """Draw an icon. "currentColor" in the file becomes the color."""
    svg = (ICON_FOLDER / f"{name}.svg").read_text(encoding="utf-8")
    QSvgRenderer(QByteArray(svg.replace("currentColor", color).encode())).render(painter, area)


def pixmap(name: str, color: str, size: int = 20, space: int = 0) -> QPixmap:
    """Return the icon as a picture, with some empty space on its right side."""
    picture = empty_picture(size + space, size)
    painter = QPainter(picture)
    draw_icon(painter, name, color, QRectF(0, 0, size, size))
    painter.end()
    return picture


def circle(name: str, color: str, background: str, size: int, icon: int,
           outline: str = "") -> QPixmap:
    """Return the icon in the middle of a circle, filled or only outlined."""
    picture = empty_picture(size, size)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QColor(outline) if outline else Qt.PenStyle.NoPen)
    painter.setBrush(QColor(background) if background else Qt.BrushStyle.NoBrush)
    painter.drawEllipse(QRectF(1, 1, size - 2, size - 2) if outline else QRectF(0, 0, size, size))
    edge = (size - icon) / 2
    draw_icon(painter, name, color, QRectF(edge, edge, icon, icon))
    painter.end()
    return picture
