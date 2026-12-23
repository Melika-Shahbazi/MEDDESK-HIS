"""Search for patients on a FHIR server and import one."""
from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QHBoxLayout, QLineEdit, QVBoxLayout, QWidget)

from meddesk.clock import display_date
from meddesk.config import fhir_server
from meddesk.fhir_transfer import (import_patient, patient_from_fhir, read_from_server,
                                   search_server, summary)
from meddesk.patients import find_same_person
from meddesk.ui.background import BackgroundTask
from meddesk.ui.widgets import Message, PersonList, button, confirm, text_label


def birth_text(birth_date: str) -> str:
    """Show a FHIR birth date, which may be missing or only a year."""
    try:
        return f"Born {display_date(date.fromisoformat(birth_date))}"
    except ValueError:
        return f"Born {birth_date} (incomplete)" if birth_date else "No birth date"


class FhirPage(QWidget):
    imported = Signal(int, str)  # patient number, message

    def __init__(self):
        super().__init__()
        self.task = None

        self.name = QLineEdit()
        self.name.returnPressed.connect(self.search)
        name_label = text_label("&Name on the server", "label")
        name_label.setTextFormat(Qt.TextFormat.AutoText)  # shows & as a shortcut
        name_label.setBuddy(self.name)
        self.search_button = button("Search", self.search, primary=True, picture="search")
        self.message = Message()
        self.results = PersonList("Patients found on the server")
        self.results.itemSelectionChanged.connect(self.update_buttons)
        self.import_button = button("Import selected patient", self.import_selected, primary=True,
                                    picture="add-person")

        search_row = QHBoxLayout()
        search_row.addWidget(self.name, 1)
        search_row.addWidget(self.search_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(10)
        layout.addWidget(text_label("Find a patient on a FHIR server", "title"))
        layout.addWidget(text_label(
            f"Server: {fhir_server()}. On a public test server, search only for invented names.",
            "muted"))
        layout.addWidget(name_label)
        layout.addLayout(search_row)
        layout.addWidget(self.message)
        layout.addWidget(self.results, 1)
        layout.addWidget(self.import_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.message.show_text("info", "Enter a name and press Search.")
        self.update_buttons()

    def busy(self) -> bool:
        return self.task is not None

    def update_buttons(self) -> None:
        self.search_button.setEnabled(not self.busy())
        self.import_button.setEnabled(not self.busy() and self.results.selected_value() is not None)

    def start(self, when_done, function, *arguments) -> None:
        """Run a function in the background, then call when_done(result)."""
        self.task = BackgroundTask(function, *arguments)
        self.task.succeeded.connect(lambda result: self.end(when_done, result))
        self.task.failed.connect(lambda text: self.end(
            lambda message: self.message.show_text("alert", message), text))
        self.update_buttons()
        self.task.start()

    def end(self, action, value) -> None:
        self.task.wait()  # the thread must be over before we let go of it
        self.task = None
        self.update_buttons()
        action(value)

    def search(self) -> None:
        if self.busy():
            return
        self.results.clear()
        self.message.show_text("info", "Searching...")
        self.start(self.show_results, search_server, self.name.text())

    def show_results(self, found: tuple[list[dict], bool]) -> None:
        patients, more = found
        for resource in patients:
            patient = summary(resource)
            self.results.add_person(
                patient["id"], patient["name"],
                f"{birth_text(patient['birth_date'])}, {patient['gender']}",
                f"Server id {patient['id']}")
        if not patients:
            self.message.show_text("info", "No patient found. Try only the family name.")
        elif more:
            self.message.show_text("info", f"The first {len(patients)} patients. The server has "
                                   "more: enter a longer name to find the right one.")
        else:
            self.message.show_text("ok", f"{len(patients)} found.")
        if patients:
            self.results.setFocus()

    def import_selected(self) -> None:
        server_id = self.results.selected_value()
        if self.busy() or server_id is None:
            return
        self.message.show_text("info", "Reading the record...")
        # Read it again, so that the newest version is imported.
        self.start(self.confirm_import, read_from_server, server_id)

    def confirm_import(self, resource: dict) -> None:
        try:
            data = patient_from_fhir(resource)
        except ValueError as error:
            self.message.show_text("alert", f"Not imported. {error}")
            return
        name = f"{data['first_name']} {data['last_name']}"
        text = (f"Import {name}, born {display_date(data['birth_date'])}, "
                f"server id {resource['id']}?")
        same = find_same_person(data["first_name"], data["last_name"], data["birth_date"])
        if same:
            numbers = ", ".join(map(str, same))
            text += (f"\n\nWarning: MedDesk already has a patient with this name and birth date "
                     f"(ID {numbers}). Check that this is another person.")
        if not confirm(self, "Import patient", text, f"Import {name}"):
            self.message.show_text("info", "Nothing was imported.")
            return
        try:
            number = import_patient(resource)
        except ValueError as error:
            self.message.show_text("alert", f"Not imported. {error}")
            return
        self.message.show_text("ok", f"{name} was imported as patient {number}.")
        self.imported.emit(number, f"{name} was imported. Allergies are not in this record: "
                           "ask the patient.")
