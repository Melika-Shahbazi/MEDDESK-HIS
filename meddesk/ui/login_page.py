"""The two screens that ask for a password: log in, and unlock."""
from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from meddesk.ui.form import Field
from meddesk.ui.theme import DARK_TEXT
from meddesk.ui.widgets import Message, button, text_label
from meddesk.users import log_in, users_exist


class Slogan(QWidget):
    """An empty wristband, as the sign of MedDesk."""

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 18, 96, 18)
        layout.setSpacing(2)
        heading, text = text_label("Check the wristband"), text_label(
            "Name, birth date, ID and allergies stay in view.")
        heading.setStyleSheet(f"color: {DARK_TEXT}; font-size: 24px; font-weight: 700;")
        text.setStyleSheet(f"color: {DARK_TEXT};")
        layout.addWidget(heading)
        layout.addWidget(text)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("white"))
        painter.drawRoundedRect(self.rect(), 26, 26)
        painter.setBrush(QColor(DARK_TEXT))
        for distance in (28, 52, 76):
            painter.drawEllipse(QPointF(self.width() - distance, self.height() / 2), 6, 6)
        painter.end()


class PasswordPage(QWidget):
    """What both screens share: the green side, a form, and one message."""
    accepted = Signal()

    def __init__(self, action: str):
        super().__init__()
        side = QWidget(objectName="side")
        side_layout = QVBoxLayout(side)
        side_layout.setContentsMargins(56, 40, 56, 40)
        side_layout.setSpacing(24)
        name = text_label("MedDesk")
        name.setStyleSheet("font-size: 44px; font-weight: bold;")
        side_layout.addStretch()
        side_layout.addWidget(name)
        side_layout.addWidget(Slogan())
        side_layout.addWidget(text_label("Demo with invented patients. Not for clinical use."))
        side_layout.addStretch()

        self.title = text_label(action, "title")
        self.password = Field("Password", QLineEdit(), required=True)
        self.password.control.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.control.returnPressed.connect(self.submit)
        self.message = Message()
        self.submit_button = button(action, self.submit, primary=True)
        form = QWidget()
        form.setFixedWidth(400)
        self.form = QVBoxLayout(form)
        self.form.setSpacing(16)
        for widget in (self.title, self.password, self.message, self.submit_button):
            self.form.addWidget(widget)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(side, 1)
        layout.addWidget(form, 1, Qt.AlignmentFlag.AlignCenter)

    def username(self) -> str:
        raise NotImplementedError  # each screen below has its own

    def submit(self) -> None:
        """Check the password. Say what is wrong, or continue."""
        password = self.password.control.text()
        self.password.control.clear()  # it never stays in the window
        try:
            log_in(self.username(), password)
        except ValueError as error:
            self.message.show_text("alert", str(error))
            self.password.control.setFocus()
            return
        self.message.clear_text()
        self.accepted.emit()


class LoginPage(PasswordPage):
    def __init__(self):
        super().__init__("Log in")
        self.name = Field("Username", QLineEdit(), required=True)
        self.name.control.returnPressed.connect(self.password.control.setFocus)
        self.form.insertWidget(1, self.name)
        QWidget.setTabOrder(self.name.control, self.password.control)
        self.open()

    def username(self) -> str:
        return self.name.control.text()

    def open(self) -> None:
        """Show an empty form. Nothing of the previous user stays."""
        self.name.control.clear()
        self.password.control.clear()
        self.message.clear_text()
        if not users_exist():
            self.message.show_text("info", "There are no accounts yet. Create the demo accounts "
                                   "in a terminal with: python -m meddesk.demo_users")
        self.name.control.setFocus()


class LockPage(PasswordPage):
    log_out = Signal()

    def __init__(self):
        super().__init__("Unlock")
        self.user = None
        self.title.setText("Screen locked")
        self.who = text_label()
        self.form.insertWidget(1, self.who)
        self.form.addWidget(button("Log out", self.log_out.emit, picture="log_out"))

    def username(self) -> str:
        return self.user["username"]

    def open(self, user: dict) -> None:
        self.user = user
        self.who.setText(f"{user['full_name']} is still logged in. "
                         "Enter the password to continue.")
        self.password.control.clear()
        self.message.clear_text()
        self.password.control.setFocus()
