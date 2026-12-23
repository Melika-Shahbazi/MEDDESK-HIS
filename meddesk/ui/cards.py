"""The parts of a patient page: action buttons, details and appointments."""
from datetime import datetime

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QSizePolicy, QToolButton, QVBoxLayout,
                               QWidget)

from meddesk.appointments import STATUSES
from meddesk.clock import display_time, short_day
from meddesk.ui.icons import circle, draw_icon
from meddesk.ui.theme import (DARK_TEXT, DEPARTMENT_IMAGES, DEPARTMENTS, IMAGE_FOLDER,
                              OTHER_DEPARTMENT, colors)
from meddesk.ui.widgets import text_label

# The icon in the corner of an appointment. The status is also written in words.
STATUS_ICONS = {"pending": "clock", "booked": "calendar", "fulfilled": "check",
                "cancelled": "close", "noshow": "warning"}


class ActionButton(QToolButton):
    """A round icon with its name below it."""

    def __init__(self, text: str, picture: str, action, primary: bool = False):
        super().__init__()
        self.picture, self.primary = picture, primary
        self.setText(text)
        self.setProperty("role", "action")
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setIconSize(QSize(60, 60))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.clicked.connect(lambda: action())
        self.apply_colors()

    def apply_colors(self) -> None:
        color, back, hover = (("white", "button", "button_hover") if self.primary
                              else ("ink", "card", "hover"))
        icon = QIcon()
        for mode, ink, background in [(QIcon.Mode.Normal, color, back),
                                      (QIcon.Mode.Active, color, hover),  # under the mouse
                                      (QIcon.Mode.Disabled, "muted", "hover")]:
            icon.addPixmap(circle(self.picture, colors[ink], colors[background], 60, 28), mode)
        self.setIcon(icon)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()  # Qt accepts only the space bar here
        else:
            super().keyPressEvent(event)


class DetailTile(QFrame):
    """One fact about a patient. A missing one says so, with an outlined circle."""

    def __init__(self, picture: str, name: str, value: str | None):
        super().__init__()
        self.setProperty("role", "card")
        self.picture, self.missing = picture, not value
        self.image = QLabel()
        self.image.setFixedSize(48, 48)
        words = QVBoxLayout()
        words.setSpacing(0)
        words.addStretch()
        words.addWidget(text_label(name, "muted"))
        words.addWidget(text_label(value or "Not recorded", "strong"))
        words.addStretch()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(9, 7, 16, 7)
        layout.setSpacing(14)
        layout.addWidget(self.image)
        layout.addLayout(words, 1)
        self.setMinimumHeight(64)
        self.apply_colors()

    def apply_colors(self) -> None:
        self.image.setPixmap(
            circle(self.picture, colors["ink"], "", 48, 22, outline=colors["border"])
            if self.missing else
            circle(self.picture, colors["white"], colors["icon_circle"], 48, 22))


class CutCard(QWidget):
    """A colored card. Its bottom right corner is cut out for a round icon."""
    CUT = 77  # size of the corner

    def __init__(self, color: str, picture: str):
        super().__init__()
        self.color, self.picture = color, picture

    def paintEvent(self, _event) -> None:  # Qt calls this to draw
        w, h, d, cut = self.width(), self.height(), 56, self.CUT  # d: twice the corner radius
        path = QPainterPath()
        path.moveTo(d / 2, 0)
        path.arcTo(QRectF(w - d, 0, d, d), 90, -90)              # top right
        path.arcTo(QRectF(w - d, h - cut - d, d, d), 0, -90)     # above the cut
        path.arcTo(QRectF(w - cut, h - cut, d, d), 90, 90)       # inside the cut
        path.arcTo(QRectF(w - cut - d, h - d, d, d), 0, -90)     # left of the cut
        path.arcTo(QRectF(0, h - d, d, d), 270, -90)             # bottom left
        path.arcTo(QRectF(0, 0, d, d), 180, -90)                 # top left
        path.closeSubpath()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        # The color is a name in theme.colors, or a fixed one of a department.
        painter.fillPath(path, QColor(colors.get(self.color, self.color)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colors["card"]))
        painter.drawEllipse(QRectF(w - 66, h - 66, 66, 66))
        draw_icon(painter, self.picture, colors["ink"], QRectF(w - 45, h - 45, 24, 24))
        painter.end()


def appointment_card(appointment: dict, extra: QWidget | None = None,
                     date_size: int = 25) -> CutCard:
    """Create the card of one appointment. extra is a button at the top right."""
    color, picture = DEPARTMENTS.get(appointment["department"], OTHER_DEPARTMENT)
    start = datetime.fromisoformat(appointment["start_at"])
    frame = CutCard(color, STATUS_ICONS[appointment["status"]])
    frame.setMinimumHeight(176)

    image = QLabel()
    image.setPixmap(circle(picture, "#FFFFFF", DARK_TEXT, 48, 22))
    doctor = QVBoxLayout()
    doctor.setSpacing(0)
    doctor.addWidget(text_label(appointment["doctor_name"], "strong"))
    doctor.addWidget(text_label(appointment["department"]))
    top = QHBoxLayout()
    top.setSpacing(12)
    top.addWidget(image)
    top.addLayout(doctor, 1)
    if extra is not None:
        top.addWidget(extra, 0, Qt.AlignmentFlag.AlignTop)

    when = text_label(f"{short_day(start.date())}\nat {start:%H:%M}")
    when.setStyleSheet(f"color: {DARK_TEXT}; font-size: {date_size}px; font-weight: 600;")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(22, 15, 22, 16)
    layout.setSpacing(4)
    layout.addLayout(top)
    layout.addStretch()
    layout.addWidget(when)
    what = text_label(f"{appointment['appointment_type']}, "
                      f"{STATUSES[appointment['status']].lower()}")
    what.setContentsMargins(0, 0, CutCard.CUT, 0)  # stay out of the corner
    layout.addWidget(what)
    # The card is light in both modes, so its text is always dark.
    for label in (doctor.itemAt(0).widget(), doctor.itemAt(1).widget(), what):
        size = 17 if label is doctor.itemAt(0).widget() else 15
        label.setStyleSheet(f"color: {DARK_TEXT}; font-size: {size}px;")
    return frame


def note_card(note: dict) -> QFrame:
    """Create the card of one clinical note, in the color of the department."""
    color, _picture = DEPARTMENTS.get(note["department"], OTHER_DEPARTMENT)
    frame = QFrame(objectName="note")
    frame.setStyleSheet(f"#note {{ background: {color}; border-radius: 26px; }}"
                        f" QLabel {{ color: {DARK_TEXT}; font-weight: 500; }}")
    frame.setMinimumHeight(56)
    signed = text_label(f"{display_time(note['written_at'])}, {note['doctor_name']}")
    signed.setStyleSheet("font-size: 15px;")
    text = text_label(note["text"])
    text.setStyleSheet("font-size: 19px;")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(24, 14, 24, 16)
    layout.setSpacing(4)
    layout.addWidget(signed)
    layout.addWidget(text)
    return frame


def draw_image(painter: QPainter, image: QPixmap, area: QRectF) -> None:
    """Draw a large picture small, and still sharp on a Retina screen."""
    ratio = painter.device().devicePixelRatioF()
    small = image.scaled(round(area.width() * ratio), round(area.height() * ratio),
                         Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    small.setDevicePixelRatio(ratio)
    size = small.deviceIndependentSize()
    painter.drawPixmap(QRectF(area.center().x() - size.width() / 2,
                              area.center().y() - size.height() / 2,
                              size.width(), size.height()), small, QRectF(small.rect()))


class DepartmentPicture(QWidget):
    """The picture of a department in two pale circles. Only decoration.

    A department without a picture shows its icon.
    """

    def __init__(self, department: str):
        super().__init__()
        self.icon = DEPARTMENTS.get(department, OTHER_DEPARTMENT)[1]
        file = DEPARTMENT_IMAGES.get(department)
        self.image = QPixmap(str(IMAGE_FOLDER / file)) if file else None
        self.setMinimumWidth(200)

    def paintEvent(self, _event) -> None:
        size = min(364, self.width(), self.height() / 1.22)  # the picture is taller
        middle = QRectF(self.rect()).center()

        def square(part: float) -> QRectF:
            """Return a square in the middle, as a part of the full size."""
            side = size * part
            return QRectF(middle.x() - side / 2, middle.y() - side / 2, side, side)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        for part, name in ((1, "card"), (0.84, "hover")):
            painter.setBrush(QColor(colors[name]))
            painter.drawEllipse(square(part))
        if self.image:
            draw_image(painter, self.image, square(1.22))
        else:
            draw_icon(painter, self.icon, colors["ink"], square(0.4))
        painter.end()
