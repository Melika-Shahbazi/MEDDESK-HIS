"""Draw the icons in the color that is needed. The files are in icons/."""
from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QPushButton

from meddesk.ui.theme import ICON_FOLDER, MUTED_INK

SIZE = 20
SHARPNESS = 2  # pixels per point, so icons stay sharp on a Retina screen


def pixmap(name: str, color: str, space: int = 0) -> QPixmap:
    """Return the icon as a picture. "currentColor" in the file is the color.

    space is the empty room on its right side.
    """
    svg = (ICON_FOLDER / f"{name}.svg").read_text(encoding="utf-8")
    picture = QPixmap((SIZE + space) * SHARPNESS, SIZE * SHARPNESS)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    QSvgRenderer(QByteArray(svg.replace("currentColor", color).encode())).render(
        painter, QRectF(0, 0, SIZE * SHARPNESS, SIZE * SHARPNESS))
    painter.end()
    picture.setDevicePixelRatio(SHARPNESS)
    return picture


def set_icon(button: QPushButton, name: str, color: str, checked_color: str = "") -> None:
    """Give a button an icon, with another color when it is checked."""
    space = 6  # Qt puts the text too close to the icon
    result = QIcon(pixmap(name, color, space))
    result.addPixmap(pixmap(name, checked_color or color, space),
                     QIcon.Mode.Normal, QIcon.State.On)
    result.addPixmap(pixmap(name, MUTED_INK, space), QIcon.Mode.Disabled)
    button.setIcon(result)
    button.setIconSize(QSize(SIZE + space, SIZE))
