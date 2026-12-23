"""The green background of the login, the lock screen and the patient's page."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QWidget

from meddesk.ui.cards import draw_image
from meddesk.ui.theme import GLASS_DARK, GLASS_LIGHT, IMAGE_FOLDER, is_dark


def color(value: tuple) -> QColor:
    """Return a color from (red, green, blue, opacity), each from 0 to 255."""
    return QColor(*value)


def glass() -> dict:
    return GLASS_DARK if is_dark() else GLASS_LIGHT


def paint_glass(painter: QPainter, area: QRectF, radius: int) -> None:
    """Draw a panel that lets the background shine through."""
    painter.setPen(QPen(color(glass()["rim"]), 1.5))
    painter.setBrush(color(glass()["panel"]))
    painter.drawRoundedRect(area.adjusted(1, 1, -1, -1), radius, radius)


def paint_background(widget: QWidget) -> None:
    """Draw the gradient, with one large panel on it. Call this in paintEvent."""
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    gradient = QLinearGradient(0, 0, 0, widget.height())
    for place, name in glass()["gradient"]:
        gradient.setColorAt(place, QColor(name))
    painter.fillRect(widget.rect(), gradient)
    paint_glass(painter, QRectF(widget.rect()).adjusted(20, 20, -20, -20), 36)
    painter.end()


class GlassPanel(QFrame):
    """A smaller panel on the large one."""

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_glass(painter, QRectF(self.rect()), 32)
        painter.end()


class WristbandPicture(QWidget):
    """An empty wristband in two pale circles. Only decoration."""

    def __init__(self):
        super().__init__()
        self.image = QPixmap(str(IMAGE_FOLDER / "login_wristband.png"))

    def paintEvent(self, _event) -> None:
        size = min(480, self.width() / 1.22, self.height())
        middle = QRectF(self.rect()).center()

        def square(part: float) -> QRectF:
            side = size * part
            return QRectF(middle.x() - side / 2, middle.y() - side / 2, side, side)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color(glass()["pale"]))
        painter.drawEllipse(square(0.86))
        painter.drawEllipse(square(0.70))
        draw_image(painter, self.image, square(1.22))
        painter.end()
