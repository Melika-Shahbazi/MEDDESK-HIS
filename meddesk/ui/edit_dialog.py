"""The window to edit one patient."""
from datetime import date

from PySide6.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout

from meddesk.clock import display_date
from meddesk.doctors import list_doctors
from meddesk.patients import (ALLERGY_STATUSES, GENDERS, changed_fields, find_same_person,
                              update_patient)
from meddesk.ui.patient_form import PatientForm
from meddesk.ui.widgets import Message, Wristband, button, confirm, text_label


class EditDialog(QDialog):
    """Edits the patient on its wristband. That patient cannot change."""

    def __init__(self, parent, patient: dict):
        super().__init__(parent)
        self.patient = patient
        self.name = f"{patient['first_name']} {patient['last_name']}"
        self.setWindowTitle("Edit patient")
        self.resize(820, 780)

        wristband = Wristband()  # shows what is saved now, not what is typed
        wristband.show_patient(patient)
        self.message = Message()
        self.form = PatientForm()
        self.form.load(patient)

        buttons = QHBoxLayout()
        buttons.addWidget(button(f"Save changes to {self.name}", self.save, primary=True))
        buttons.addWidget(button("Close without saving", self.reject))
        buttons.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addWidget(text_label("Edit patient", "title"))
        layout.addWidget(wristband)
        layout.addWidget(self.message)
        layout.addWidget(self.form, 1)
        layout.addLayout(buttons)

    def describe(self, field: str, value) -> str:
        """Return a saved value in the words of the screen."""
        if field == "allergy_status":
            return ALLERGY_STATUSES[value]
        if value is None:
            return "nothing"
        if field == "gender":
            return GENDERS[value]
        if field == "birth_date":
            return display_date(date.fromisoformat(value))
        if field == "doctor_id":
            return next(d["name"] for d in list_doctors() if d["doctor_id"] == value)
        return ", ".join(str(value).splitlines())

    def save(self) -> None:
        """Show what changes, before and after, and save it if the user agrees."""
        problem = self.form.check()
        if problem:
            self.message.show_text("alert", problem)
            return
        data = self.form.data()
        try:
            changes = changed_fields(self.patient, data)
        except ValueError as error:
            self.message.show_text("alert", f"Not saved. {error}")
            return
        if not changes:
            self.message.show_text("info", "Nothing was changed.")
            return

        labels = {name: field.label.text().removesuffix(" (optional)")
                  for name, field in self.form.fields.items()}
        labels.update(allergy_status="Allergy status", allergies="Allergies")
        lines = [f"{labels[field]}: {self.describe(field, before)}  →  {self.describe(field, after)}"
                 for field, (before, after) in changes.items()]
        text = (f"Change the record of {self.name}, ID {self.patient['patient_id']}?\n\n"
                + "\n".join(lines))
        same = [number for number in find_same_person(
                    data["first_name"].strip(), data["last_name"].strip(), data["birth_date"])
                if number != self.patient["patient_id"]]
        if same:
            text += ("\n\nWarning: another patient has this name and birth date "
                     f"(ID {', '.join(map(str, same))}).")
        if not confirm(self, "Save changes", text, f"Change {self.name}", keep="Keep editing"):
            return
        try:
            update_patient(self.patient["patient_id"], data)
        except ValueError as error:
            self.message.show_text("alert", f"Not saved. {error}")
            return
        self.accept()
