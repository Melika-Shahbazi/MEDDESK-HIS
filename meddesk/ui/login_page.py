"""The two screens that ask for a password: log in, and unlock."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from meddesk.ui.form import Field
from meddesk.ui.glass import WristbandPicture, paint_background
from meddesk.ui.theme import switch_mode
from meddesk.ui.widgets import Message, button, logo, round_button, text_label
from meddesk.users import log_in, users_exist


class PasswordPage(QWidget):
    """What both screens share: the wristband, a form, and one message."""
    accepted = Signal()

    def __init__(self, first: str, second: str, action: str):
        """first and second are the two lines of the heading."""
        super().__init__()
        self.setObjectName("glass")
        top = QHBoxLayout()
        top.addLayout(logo())
        top.addStretch()
        top.addWidget(round_button("Switch between light and dark", "theme", switch_mode))
        slogan = text_label("Check the wristband")
        slogan.setStyleSheet("font-size: 32px; font-weight: 700;")
        promise = text_label("Name, birth date, ID and allergies stay in view.")
        promise.setStyleSheet("font-size: 19px;")
        side = QVBoxLayout()
        side.setContentsMargins(28, 20, 28, 24)
        side.setSpacing(4)
        side.addLayout(top)
        side.addWidget(WristbandPicture(), 1)
        side.addWidget(slogan)
        side.addWidget(promise)

        self.password = Field("Password", QLineEdit(), required=True)
        self.password.control.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.control.returnPressed.connect(self.submit)
        self.message = Message()
        self.submit_button = button(action, self.submit, primary=True)
        self.submit_button.setProperty("large", True)
        heading = QVBoxLayout()
        heading.setSpacing(0)
        for text, weight in ((first, 300), (second, 700)):
            label = text_label(text)
            label.setStyleSheet(f"font-size: 50px; font-weight: {weight};")
            heading.addWidget(label)
        inputs = QWidget()
        inputs.setFixedWidth(420)
        self.form = QVBoxLayout(inputs)
        self.form.setContentsMargins(0, 0, 0, 0)
        self.form.setSpacing(20)
        self.form.addLayout(heading)
        for widget in (self.password, self.message, self.submit_button):
            self.form.addWidget(widget)
        panel = QFrame(objectName="form")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(40, 28, 40, 20)
        panel_layout.addStretch()
        panel_layout.addWidget(inputs, 0, Qt.AlignmentFlag.AlignHCenter)
        panel_layout.addStretch()
        panel_layout.addWidget(text_label(
            "Demo with invented patients. Not for clinical use.", "muted"))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setSpacing(20)
        layout.addLayout(side, 115)
        layout.addWidget(panel, 100)

    def paintEvent(self, _event) -> None:
        paint_background(self)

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
        super().__init__("Welcome to", "MedDesk", "Log in")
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
        super().__init__("Screen", "locked", "Unlock")
        self.user = None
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
