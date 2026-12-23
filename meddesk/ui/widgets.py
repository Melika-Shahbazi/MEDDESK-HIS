"""Small building blocks that every page uses."""
from datetime import date

from PySide6.QtCore import QPointF, QRect, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QSizePolicy, QStyle, QStyledItemDelegate,
                               QVBoxLayout)

from meddesk.clock import age_on, clinic_today, display_date
from meddesk.patients import allergy_summary
from meddesk.ui.icons import pixmap, set_icon
from meddesk.ui.theme import (INK, LINE, MUTED_INK, NAVY, PAPER, PETROL, SELECTED, STATUS,
                              SURFACE)


def text_label(text: str = "", role: str = "") -> QLabel:
    """Create a label that shows text exactly as it is.

    Qt would otherwise read a name such as "<b>Ann</b>" as formatting. Names
    from a server could use that to change what the screen shows.
    """
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setProperty("role", role)  # the style sheet uses it
    return label


def button(text: str, action, primary: bool = False, picture: str = "",
           danger: bool = False) -> QPushButton:
    """Create a button that calls action when it is pressed."""
    widget = QPushButton(text)
    widget.setProperty("role", "primary" if primary else "danger" if danger else "")
    if picture:
        set_icon(widget, picture, "#FFFFFF" if primary else PETROL)
    widget.setAutoDefault(True)  # the Enter key works when it has the focus
    widget.clicked.connect(lambda: action())
    return widget


def card() -> tuple[QFrame, QVBoxLayout]:
    """Create a white panel. Return it with the layout to fill."""
    frame = QFrame()
    frame.setProperty("role", "card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(20, 16, 20, 16)
    layout.setSpacing(10)
    return frame, layout


class Message(QFrame):
    """A message with an icon and a color. Hidden while there is no text."""

    def __init__(self, small: bool = False):
        """small makes it a short status next to other text."""
        super().__init__()
        self.setObjectName("message")
        self.picture = QLabel()
        self.label = text_label()
        self.label.setWordWrap(not small)
        if small:  # as large as its text, never stretched
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(*((10, 4, 10, 4) if small else (12, 8, 12, 8)))
        layout.setSpacing(8)
        layout.addWidget(self.picture, 0, Qt.AlignmentFlag.AlignVCenter if small
                         else Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self.label, 1)
        if not small:
            self.hide()

    def text(self) -> str:
        return self.label.text()

    def show_text(self, kind: str, text: str) -> None:
        """Show the text. kind is a key of theme.STATUS."""
        self.set_content(kind, text)
        self.show()

    def set_content(self, kind: str, text: str) -> None:
        color, background, picture = STATUS[kind]
        self.kind = kind
        self.picture.setPixmap(pixmap(picture, color))
        self.label.setText(text)
        self.setAccessibleName(text)
        self.setStyleSheet(f"#message {{ background: {background}; border-radius: 6px; }}"
                           f" QLabel {{ color: {color}; font-weight: bold; }}")

    def clear_text(self) -> None:
        self.label.clear()
        self.hide()


def status(kind: str, text: str) -> Message:
    """Create a short status, such as "Booked".

    It appears together with the page it is put in. Calling show() here would
    open it as a separate window for a moment, and take the keyboard focus.
    """
    widget = Message(small=True)
    widget.set_content(kind, text)
    return widget


class RowPainter(QStyledItemDelegate):
    """Draws one row of a PersonList: a bold name, a second line, a number."""

    def sizeHint(self, _option, _index) -> QSize:
        return QSize(200, 62)

    def paint(self, painter, option, index) -> None:  # Qt calls this for each row
        first, second, number = index.data(Qt.ItemDataRole.UserRole + 1)
        painter.save()
        area = option.rect
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        painter.fillRect(area, QColor(SELECTED if selected else SURFACE))
        painter.setPen(QColor(LINE))
        painter.drawLine(area.bottomLeft(), area.bottomRight())
        if selected:  # a bar too, so that color is not the only sign
            painter.fillRect(QRect(area.left(), area.top(), 5, area.height()), QColor(PETROL))

        text = area.adjusted(16, 9, -14, -9)
        font = option.font
        width = painter.fontMetrics().horizontalAdvance(number)
        painter.setPen(QColor(INK))
        painter.drawText(text, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, number)
        text.setWidth(text.width() - width - (10 if number else 0))
        for line, bold, color, side in ((first, True, INK, Qt.AlignmentFlag.AlignTop),
                                        (second, False, INK if selected else MUTED_INK,
                                         Qt.AlignmentFlag.AlignBottom)):
            font.setBold(bold)
            painter.setFont(font)
            painter.setPen(QColor(color))
            shown = painter.fontMetrics().elidedText(line, Qt.TextElideMode.ElideRight, text.width())
            painter.drawText(text, side | Qt.AlignmentFlag.AlignLeft, shown)
        painter.restore()


class PersonList(QListWidget):
    """A list of people. The value of a row is its number."""

    def __init__(self, name: str):
        super().__init__()
        self.setAccessibleName(name)
        self.setItemDelegate(RowPainter(self))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def add_person(self, value, first: str, second: str, number: str = "") -> QListWidgetItem:
        full_text = ", ".join(part for part in (first, second, number) if part)
        item = QListWidgetItem(full_text)  # what a screen reader says
        item.setToolTip(full_text)         # a very long name is cut in the row
        item.setData(Qt.ItemDataRole.UserRole, value)
        item.setData(Qt.ItemDataRole.UserRole + 1, (first, second, number))
        self.addItem(item)
        return item

    def selected_value(self):
        """Return the value of the highlighted row, or None.

        Not currentItem(): when the list gets the keyboard focus, Qt makes the
        first row current without highlighting it, so nobody chose it.
        """
        items = self.selectedItems()
        return items[0].data(Qt.ItemDataRole.UserRole) if items else None


# How serious each allergy state looks on the wristband
ALLERGY_KINDS = {"recorded": "alert", "none_known": "ok", "not_recorded": "warning"}


class Wristband(QFrame):
    """The strip at the top of a patient: who is this, and which allergies?

    It looks like a hospital wristband, so it is always recognized.
    """

    def __init__(self):
        super().__init__()
        self.name = text_label()
        self.name.setStyleSheet("font-size: 26px; font-weight: bold;")
        self.birth = text_label()
        self.number = text_label()
        self.allergies = Message()

        facts = QHBoxLayout()
        facts.setSpacing(28)
        facts.addWidget(self.birth)
        facts.addWidget(self.number)
        facts.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 14, 96, 14)  # room for the holes on the right
        layout.setSpacing(6)
        layout.addWidget(self.name)
        layout.addLayout(facts)
        layout.addWidget(self.allergies)
        for label in (self.birth, self.number):
            label.setWordWrap(False)

    def show_patient(self, patient: dict) -> None:
        birth_date = date.fromisoformat(patient["birth_date"])
        age = age_on(birth_date, clinic_today())
        self.name.setText(f"{patient['first_name']} {patient['last_name']}")
        self.birth.setText(f"Born {display_date(birth_date)} ({age} years)")
        self.number.setText(f"Patient ID {patient['patient_id']}")
        self.allergies.show_text(ALLERGY_KINDS[patient["allergy_status"]],
                                 allergy_summary(patient))

    def paintEvent(self, _event) -> None:  # Qt calls this to draw the frame
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(NAVY), 2))
        painter.setBrush(QColor(SURFACE))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 22, 22)
        painter.setBrush(QColor(PAPER))
        for distance in (28, 52, 76):  # the holes that close a wristband
            painter.drawEllipse(QPointF(self.width() - distance, self.height() / 2), 6, 6)
        painter.end()


def confirm(parent, title: str, text: str, action: str, keep: str = "Cancel") -> bool:
    """Ask before an important step. Return True if the user agrees.

    keep is the text of the button that changes nothing. It is the default, so
    pressing Enter by accident does nothing. If the page is hidden, for example
    because the screen is locked, nothing is asked and the answer is no.
    """
    if not parent.isVisible():
        return False
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(text)
    agree = box.addButton(action, QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton(keep, QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.exec()
    return box.clickedButton() is agree
