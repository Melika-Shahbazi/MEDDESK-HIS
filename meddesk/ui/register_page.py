"""The page to register a new patient."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from meddesk.clock import display_date
from meddesk.patients import add_patient, find_same_person
from meddesk.ui.patient_form import PatientForm
from meddesk.ui.widgets import Message, button, confirm, text_label


class RegisterPage(QWidget):
    registered = Signal(int, str)  # patient number, message

    def __init__(self):
        super().__init__()
        self.message = Message()
        self.form = PatientForm()

        buttons = QHBoxLayout()
        buttons.addWidget(button("Register patient", self.save, primary=True, picture="add-person"))
        buttons.addWidget(button("Clear form", self.ask_to_clear))
        buttons.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addWidget(text_label("Register a patient", "title"))
        layout.addWidget(text_label("This is a demo: enter invented people only.", "muted"))
        layout.addWidget(self.message)
        layout.addWidget(self.form, 1)
        layout.addLayout(buttons)

    def save(self) -> None:
        problem = self.form.check()
        if problem:
            self.message.show_text("alert", problem)
            return
        data = self.form.data()
        name = f"{data['first_name'].strip()} {data['last_name'].strip()}"
        same = find_same_person(data["first_name"].strip(), data["last_name"].strip(),
                                data["birth_date"])
        if same and not confirm(
                self, "Same name and birth date",
                f"MedDesk already has {name}, born {display_date(data['birth_date'])} "
                f"(ID {', '.join(map(str, same))}).\n\nRegister another person with the same "
                "name and birth date?", f"Register another {name}"):
            self.message.show_text("info", "Not saved. Look for the patient in the list first.")
            return
        try:
            number = add_patient(data)
        except ValueError as error:
            self.message.show_text("alert", f"Not saved. {error}")
            return
        self.clear()
        self.registered.emit(number, f"{name} was registered with patient ID {number}.")

    def clear(self) -> None:
        self.message.clear_text()
        self.form.clear()

    def ask_to_clear(self) -> None:
        if confirm(self, "Clear form", "Remove everything you typed in this form?", "Clear form"):
            self.clear()
            self.form.fields["first_name"].control.setFocus()

    def unsaved(self) -> bool:
        """Return True if someone started to fill in the form."""
        fields = self.form.fields
        return any(fields[name].control.text().strip()
                   for name in ("first_name", "last_name", "birth_date"))
