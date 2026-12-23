"""Small building blocks that every page uses."""
from datetime import date

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout

from meddesk.clock import age_on, clinic_today, display_date
from meddesk.ui.theme import NAVY, PAPER, STATUS, SURFACE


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


def button(text: str, action, primary: bool = False) -> QPushButton:
    """Create a button that calls action when it is pressed."""
    widget = QPushButton(text)
    widget.setProperty("role", "primary" if primary else "")
    widget.setAutoDefault(True)  # the Enter key works when it has the focus
    widget.clicked.connect(lambda: action())
    return widget


class Message(QLabel):
    """A message with an icon and a color. Hidden while there is no text."""

    def __init__(self):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.hide()

    def show_text(self, kind: str, text: str) -> None:
        """Show the text. kind is a key of theme.STATUS."""
        color, background, icon = STATUS[kind]
        self.setText(f"{icon}  {text}")
        self.setStyleSheet(f"color: {color}; background: {background};"
                           f" border-left: 5px solid {color}; padding: 10px;")
        self.show()

    def clear_text(self) -> None:
        self.setText("")
        self.hide()


def allergy_text(patient: dict) -> tuple[str, str]:
    """Return the kind of message and the text for the three allergy states."""
    if patient["allergy_status"] == "recorded":
        return "alert", "Allergies: " + ", ".join(patient["allergies"].splitlines())
    if patient["allergy_status"] == "none_known":
        return "ok", "No known allergies"
    return "warning", "Allergies not recorded"


class Wristband(QFrame):
    """The strip at the top of a patient: who is this, and which allergies?

    It looks like a hospital wristband, so it is always recognized.
    """

    def __init__(self):
        super().__init__()
        self.name = text_label()
        self.name.setStyleSheet("font-size: 24px; font-weight: bold;")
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
        self.allergies.show_text(*allergy_text(patient))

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


def confirm(parent, title: str, text: str, action: str) -> bool:
    """Ask before an important step. Return True if the user agrees.

    Cancel is the default, so pressing Enter by accident does nothing.
    """
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(text)
    agree = box.addButton(action, QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.exec()
    return box.clickedButton() is agree
