"""What a user sees after the login: a menu at the top, one page below it."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QStackedWidget,
                               QVBoxLayout, QWidget)

from meddesk.access import current_user
from meddesk.doctors import own_department
from meddesk.ui.audit_page import AuditPage
from meddesk.ui.booking_page import BookingPage
from meddesk.ui.fhir_page import FhirPage
from meddesk.ui.hl7_page import Hl7Page
from meddesk.ui.glass import paint_background
from meddesk.ui.icons import circle
from meddesk.ui.my_appointments_page import MyAppointmentsPage
from meddesk.ui.patients_page import PatientsPage
from meddesk.ui.register_page import RegisterPage
from meddesk.ui.theme import colors, switch_mode
from meddesk.ui.users_page import UsersPage
from meddesk.ui.widgets import button, confirm, logo, round_button, text_label
from meddesk.users import ROLES


class UserPicture(QLabel):
    """The round picture next to the name of the user."""

    def __init__(self):
        super().__init__()
        self.apply_colors()

    def apply_colors(self) -> None:
        self.setPixmap(circle("person", colors["white"], colors["button"], 52, 22))


class Workspace(QWidget):
    """Built again for each login, so nothing of the previous user can stay."""
    lock = Signal()
    log_out = Signal()

    def __init__(self):
        super().__init__()
        user = current_user()
        self.pages = QStackedWidget()
        self.menu_buttons = []
        self.group = QButtonGroup(self)  # only one can be checked at a time

        menu = QFrame(objectName="menu")
        items = QHBoxLayout(menu)
        items.setContentsMargins(4, 4, 4, 4)
        items.setSpacing(4)
        for text, picture, page in self.build_pages(user["role"]):
            self.pages.addWidget(page)
            item = button(text, lambda page=page: self.open_page(page), picture=picture)
            item.setCheckable(True)
            self.group.addButton(item)
            items.addWidget(item)
            self.menu_buttons.append(item)

        person = QVBoxLayout()
        person.setSpacing(0)
        person.addStretch()
        role_name = ", ".join(part for part in (ROLES[user["role"]], own_department()) if part)
        for text, role in ((user["full_name"], "strong"), (role_name, "muted")):
            label = text_label(text, role)
            label.setWordWrap(False)
            person.addWidget(label)
        person.addStretch()
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addLayout(logo())
        top.addStretch()
        top.addWidget(menu)
        top.addStretch()
        top.addWidget(round_button("Switch between light and dark", "theme", switch_mode))
        top.addWidget(round_button("Lock the screen", "lock", self.lock.emit))
        top.addWidget(round_button("Log out", "log_out", self.log_out.emit))
        top.addSpacing(8)
        top.addWidget(UserPicture())
        top.addSpacing(4)
        top.addLayout(person)

        layout = QVBoxLayout(self)
        self.is_glass = user["role"] == "patient"  # their page looks like the login
        if self.is_glass:
            self.setObjectName("glass")
        layout.setContentsMargins(*((46, 38, 46, 34) if self.is_glass else (36, 18, 36, 14)))
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addWidget(self.pages, 1)
        layout.addWidget(text_label("Demo with invented patients. Not for clinical use.", "muted"))
        self.open_page(self.pages.widget(0))

    def paintEvent(self, event) -> None:
        if self.is_glass:
            paint_background(self)
        else:
            super().paintEvent(event)

    def build_pages(self, role: str) -> list[tuple[str, str, QWidget]]:
        """Return (title, icon, page) for what this role can do."""
        self.patients_page = self.register_page = self.fhir_page = None
        self.hl7_page = self.booking_page = None
        if role == "reception":
            self.patients_page = PatientsPage()
            self.patients_page.register.connect(lambda: self.open_page(self.register_page))
            self.patients_page.booking.connect(self.open_booking)
            self.register_page = RegisterPage()
            self.register_page.registered.connect(self.open_patient)
            self.fhir_page = FhirPage()
            self.fhir_page.imported.connect(self.open_patient)
            self.hl7_page = Hl7Page()
            self.hl7_page.opened.connect(self.open_patient)
            return [("Patients", "patients", self.patients_page),
                    ("Register patient", "add_person", self.register_page),
                    ("FHIR server", "fhir_server", self.fhir_page),
                    ("HL7", "message", self.hl7_page)]
        if role == "doctor":
            self.patients_page = PatientsPage(own_department() or "Doctor", "My patients")
            return [("My patients", "patients", self.patients_page)]
        if role == "patient":
            return [("My appointments", "calendar", MyAppointmentsPage())]
        if role == "admin":
            return [("Users", "users_key", UsersPage()), ("Audit log", "document", AuditPage())]
        raise ValueError(f"No pages for the role {role}")

    def open_page(self, page: QWidget) -> None:
        """Open a page of the menu. A booking that was not finished is closed."""
        if not self.close_booking():
            page = self.patients_page  # stay: the booking belongs to this page
        else:
            self.pages.setCurrentWidget(page)
        self.menu_buttons[self.pages.indexOf(page)].setChecked(True)
        self.set_focus()

    def open_booking(self, patient: dict) -> None:
        """Open a new booking page for this patient."""
        self.booking_page = BookingPage(patient)
        self.booking_page.closed.connect(lambda: self.open_page(self.patients_page))
        self.booking_page.booked.connect(self.open_patient)
        self.pages.addWidget(self.booking_page)
        self.pages.setCurrentWidget(self.booking_page)
        self.set_focus()

    def close_booking(self) -> bool:
        """Remove the booking page. Return False if the user wants to stay."""
        page = self.booking_page
        if page is None:
            return True
        if page.unsaved() and not confirm(
                self, "Leave the booking", f"Leave without booking for {page.name}?\n\n"
                "The reason and the notes you typed are lost.", "Leave", keep="Stay"):
            return False
        self.booking_page = None
        self.pages.removeWidget(page)
        page.hide()
        page.deleteLater()  # the next booking starts empty
        return True

    def set_focus(self) -> None:
        """Put the keyboard where the work starts: the search, or the navigation."""
        page = self.pages.currentWidget()
        (page.search if page is self.patients_page else self.group.checkedButton()).setFocus()

    def open_patient(self, patient_id: int, message: str) -> None:
        """Show a patient that was just registered, imported or changed."""
        self.open_page(self.patients_page)
        self.patients_page.show_patient(patient_id, message)

    def unsaved(self) -> bool:
        """Return True if a note, a new patient or a booking was typed and not saved."""
        return any(page is not None and page.unsaved()
                   for page in (self.patients_page, self.register_page, self.booking_page))

    def wait_for_tasks(self) -> None:
        """Wait for network calls: at most a few seconds, they have a time limit."""
        if self.hl7_page is not None:
            self.hl7_page.stop_receiver()
        for page in (self.patients_page, self.fhir_page):
            if page is not None and page.task is not None:
                page.task.wait()
