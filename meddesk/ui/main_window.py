"""The window. It shows the login, the workspace of the user, or the lock screen."""
import time

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtWidgets import QApplication, QMainWindow, QStackedWidget

from meddesk.access import current_user
from meddesk.ui.login_page import LockPage, LoginPage
from meddesk.ui.widgets import confirm
from meddesk.ui.workspace import Workspace
from meddesk.users import log_out

LOCK_AFTER_SECONDS = 5 * 60
ACTIVITY = (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove,
            QEvent.Type.Wheel)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MedDesk demo")
        self.resize(1440, 820)
        self.setMinimumSize(1280, 700)
        self.workspace = None
        self.last_activity = time.time()

        self.login_page = LoginPage()
        self.login_page.accepted.connect(self.open_workspace)
        self.lock_page = LockPage()
        self.lock_page.accepted.connect(self.unlock)
        self.lock_page.log_out.connect(self.ask_to_log_out)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.login_page)
        self.stack.addWidget(self.lock_page)
        self.setCentralWidget(self.stack)

        QApplication.instance().installEventFilter(self)  # sees every key and click
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.lock_if_idle)
        self.timer.start(5000)

    def open_workspace(self) -> None:
        self.last_activity = time.time()
        self.workspace = Workspace()
        self.workspace.lock.connect(self.lock)
        self.workspace.log_out.connect(self.ask_to_log_out)
        self.stack.addWidget(self.workspace)
        self.stack.setCurrentWidget(self.workspace)
        self.workspace.set_focus()  # only a visible page can take the focus

    def eventFilter(self, _watched, event) -> bool:  # Qt calls this for every event
        if event.type() in ACTIVITY:
            # Check first: after the computer slept, moving the mouse must
            # lock the screen, not count as "still here".
            if self.lock_if_idle():
                return True  # the click or key goes no further
            self.last_activity = time.time()
        return False

    def is_open(self) -> bool:
        """Return True if patient data can be on the screen."""
        return self.workspace is not None and self.stack.currentWidget() is self.workspace

    def lock_if_idle(self) -> bool:
        """Lock after some minutes without a key or the mouse. Return True if it did."""
        # time.time() goes on while the computer sleeps. A Qt timer may not.
        if self.is_open() and time.time() - self.last_activity >= LOCK_AFTER_SECONDS:
            self.lock()
            return True
        return False

    def lock(self) -> None:
        """Hide everything behind the lock screen.

        Text typed on a page is kept. An open window, such as a booking, is
        closed without saving.
        """
        if not self.is_open():
            return
        self.stack.setCurrentWidget(self.lock_page)  # first: hidden pages ask nothing
        self.close_dialogs()
        self.lock_page.open(current_user())

    def close_dialogs(self) -> None:
        """Close open windows such as a booking. They show a patient too."""
        for widget in QApplication.topLevelWidgets():
            if widget is not self and widget.isVisible():
                widget.close()  # the same as Cancel: nothing is saved

    def unlock(self) -> None:
        self.last_activity = time.time()
        self.stack.setCurrentWidget(self.workspace)
        self.workspace.set_focus()

    def ask_to_log_out(self) -> None:
        if self.workspace.unsaved() and not confirm(
                self, "Log out", "Something you typed is not saved: a clinical note, a new "
                "patient or a booking. Log out and lose it?", "Log out and lose it", keep="Stay"):
            return
        self.end_workspace()

    def end_workspace(self) -> None:
        """Finish the running work, end the session and go back to the login."""
        if self.workspace is None:
            return
        self.stack.setCurrentWidget(self.login_page)
        self.close_dialogs()
        self.workspace.wait_for_tasks()
        QApplication.processEvents()  # deliver the results while the pages exist
        log_out()
        self.stack.removeWidget(self.workspace)
        self.workspace.deleteLater()
        self.workspace = None
        self.login_page.open()

    def closeEvent(self, event) -> None:  # Qt calls this when the window closes
        if self.workspace is not None and self.workspace.unsaved() and not confirm(
                self, "Close MedDesk", "Something you typed is not saved: a clinical note, a "
                "new patient or a booking. Close and lose it?", "Close and lose it", keep="Stay"):
            event.ignore()
            return
        self.timer.stop()
        QApplication.instance().removeEventFilter(self)
        self.end_workspace()
        event.accept()
