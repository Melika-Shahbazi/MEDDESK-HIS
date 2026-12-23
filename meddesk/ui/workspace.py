"""What a user sees after the login: navigation on the left, one page on the right."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget)

from meddesk.access import current_user
from meddesk.ui.audit_page import AuditPage
from meddesk.ui.fhir_page import FhirPage
from meddesk.ui.hl7_page import Hl7Page
from meddesk.ui.icons import set_icon
from meddesk.ui.my_appointments_page import MyAppointmentsPage
from meddesk.ui.patients_page import PatientsPage
from meddesk.ui.register_page import RegisterPage
from meddesk.ui.theme import NAVY
from meddesk.ui.users_page import UsersPage
from meddesk.ui.widgets import button, text_label
from meddesk.users import ROLES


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

        navigation = QWidget(objectName="navigation")
        navigation.setFixedWidth(232)
        menu = QVBoxLayout(navigation)
        menu.setContentsMargins(16, 24, 16, 20)
        menu.setSpacing(6)
        title = text_label("MedDesk")
        title.setStyleSheet("font-size: 24px; font-weight: bold; padding-left: 12px;")
        menu.addWidget(title)
        menu.addSpacing(14)
        for text, picture, page in self.build_pages(user["role"]):
            self.pages.addWidget(page)
            item = button(text, lambda page=page: self.open_page(page))
            set_icon(item, picture, "#DCE8EB", checked_color=NAVY)
            item.setCheckable(True)
            self.group.addButton(item)
            menu.addWidget(item)
            self.menu_buttons.append(item)

        menu.addStretch()
        separator = QWidget(objectName="separator")
        separator.setFixedHeight(1)
        menu.addWidget(separator)
        menu.addSpacing(8)
        name = text_label(user["full_name"])
        name.setStyleSheet("font-weight: bold;")
        person = QVBoxLayout()
        person.setContentsMargins(12, 0, 0, 6)
        person.setSpacing(0)
        person.addWidget(name)
        person.addWidget(text_label(ROLES[user["role"]], "muted"))
        menu.addLayout(person)
        row = QHBoxLayout()
        row.setSpacing(8)
        for text, picture, signal in [("Lock", "lock", self.lock),
                                      ("Log out", "log-out", self.log_out)]:
            item = button(text, signal.emit)
            item.setProperty("role", "small")
            set_icon(item, picture, "#FFFFFF")
            row.addWidget(item)
        menu.addLayout(row)
        menu.addSpacing(4)
        menu.addWidget(text_label("Demo with invented patients. Not for clinical use.", "muted"))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(navigation)
        layout.addWidget(self.pages, 1)
        self.open_page(self.pages.widget(0))

    def build_pages(self, role: str) -> list[tuple[str, str, QWidget]]:
        """Return (title, icon, page) for what this role can do."""
        self.patients_page = self.register_page = self.fhir_page = None
        self.hl7_page = None
        if role == "reception":
            self.patients_page = PatientsPage()
            self.register_page = RegisterPage()
            self.register_page.registered.connect(self.open_patient)
            self.fhir_page = FhirPage()
            self.fhir_page.imported.connect(self.open_patient)
            self.hl7_page = Hl7Page()
            self.hl7_page.opened.connect(self.open_patient)
            return [("Patients", "people", self.patients_page),
                    ("Register patient", "add-person", self.register_page),
                    ("FHIR server", "server", self.fhir_page),
                    ("HL7 messages", "message", self.hl7_page)]
        if role == "doctor":
            self.patients_page = PatientsPage("My patients")
            return [("My patients", "people", self.patients_page)]
        if role == "patient":
            return [("My appointments", "calendar", MyAppointmentsPage())]
        if role == "admin":
            return [("Users", "key", UsersPage()), ("Audit log", "log", AuditPage())]
        raise ValueError(f"No pages for the role {role}")

    def open_page(self, page: QWidget) -> None:
        self.pages.setCurrentWidget(page)
        self.menu_buttons[self.pages.indexOf(page)].setChecked(True)
        self.set_focus()

    def set_focus(self) -> None:
        """Put the keyboard where the work starts: the search, or the navigation."""
        page = self.pages.currentWidget()
        (page.search if page is self.patients_page else self.group.checkedButton()).setFocus()

    def open_patient(self, patient_id: int, message: str) -> None:
        """Show a patient that was just registered, imported or changed."""
        self.open_page(self.patients_page)
        self.patients_page.show_patient(patient_id, message)

    def unsaved(self) -> bool:
        """Return True if a note or a new patient was typed and not saved."""
        return any(page is not None and page.unsaved()
                   for page in (self.patients_page, self.register_page))

    def wait_for_tasks(self) -> None:
        """Wait for network calls: at most a few seconds, they have a time limit."""
        if self.hl7_page is not None:
            self.hl7_page.stop_receiver()
        for page in (self.patients_page, self.fhir_page):
            if page is not None and page.task is not None:
                page.task.wait()
