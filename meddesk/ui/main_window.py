"""The main window: navigation on the left, one page on the right."""
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QMainWindow, QStackedWidget,
                               QVBoxLayout, QWidget)

from meddesk.ui.fhir_page import FhirPage
from meddesk.ui.patients_page import PatientsPage
from meddesk.ui.register_page import RegisterPage
from meddesk.ui.widgets import button, text_label


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MedDesk demo")
        self.resize(1180, 760)
        self.setMinimumSize(900, 600)

        self.patients_page = PatientsPage()
        self.register_page = RegisterPage()
        self.register_page.registered.connect(self.open_patient)
        self.fhir_page = FhirPage()
        self.fhir_page.imported.connect(self.open_patient)
        self.pages = QStackedWidget()

        navigation = QWidget(objectName="navigation")
        navigation.setFixedWidth(210)
        menu = QVBoxLayout(navigation)
        menu.setContentsMargins(12, 20, 12, 20)
        menu.addWidget(text_label("MedDesk", "title"))
        menu.addSpacing(16)
        group = QButtonGroup(self)  # only one can be checked at a time
        self.menu_buttons = []
        for title, page in [("Patients", self.patients_page),
                            ("Register patient", self.register_page),
                            ("FHIR server", self.fhir_page)]:
            self.pages.addWidget(page)
            item = button(title, lambda page=page: self.open_page(page))
            item.setCheckable(True)
            group.addButton(item)
            menu.addWidget(item)
            self.menu_buttons.append(item)
        menu.addStretch()
        menu.addWidget(text_label("Demo with invented patients. Not for clinical use."))

        center = QWidget()
        layout = QHBoxLayout(center)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(navigation)
        layout.addWidget(self.pages, 1)
        self.setCentralWidget(center)
        self.open_page(self.patients_page)
        self.patients_page.search.setFocus()

    def open_page(self, page: QWidget) -> None:
        self.pages.setCurrentWidget(page)
        self.menu_buttons[self.pages.indexOf(page)].setChecked(True)

    def open_patient(self, patient_id: int, message: str) -> None:
        """Show a patient that was just registered or imported."""
        self.open_page(self.patients_page)
        self.patients_page.show_patient(patient_id, message)

    def closeEvent(self, event) -> None:  # Qt calls this when the window closes
        self.hide()
        for page in (self.patients_page, self.fhir_page):
            if page.task is not None:
                page.task.wait()  # at most a few seconds: requests have a time limit
        event.accept()
