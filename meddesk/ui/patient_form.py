"""The form with everything about a patient, to register or to edit one."""
from datetime import date

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from meddesk.clock import age_on, clinic_today, display_date
from meddesk.doctors import list_doctors
from meddesk.patients import ALLERGY_STATUSES, GENDERS, patient_errors
from meddesk.ui.form import (Choice, DateField, Field, RadioChoice, TextArea,
                             show_errors, show_first_error)
from meddesk.ui.widgets import PillChoice, card, text_label

BLOOD_TYPES = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]

# Each section: a heading, then its rows of fields
SECTIONS = [
    ("Who is it?", [["first_name", "last_name", "birth_date"], ["gender"]]),
    ("Allergies", [["allergies"], ["allergy_list"]]),
    ("Contact details", [["phone", "email"], ["address", "postcode", "city"]]),
    ("Care", [["doctor_id", "insurance", "blood_type"]]),
    ("Emergency contact", [["contact_name", "contact_relation", "contact_phone"]]),
    ("Other", [["notes"]]),
]


def describe_birth_date(day: date) -> str:
    """Show the date with the age, which reveals a wrong year at once."""
    if day > clinic_today():
        return f"{display_date(day)}, in the future"
    return f"{display_date(day)}, {age_on(day, clinic_today())} years old"


class PatientForm(QScrollArea):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.clear()

    def clear(self) -> None:
        """Build an empty form. Nothing of an earlier patient can stay behind."""
        doctors = [(f"{doctor['name']}, {doctor['department']}", doctor["doctor_id"])
                   for doctor in list_doctors()]
        self.fields = {
            "first_name": Field("First name", QLineEdit(), required=True),
            "last_name": Field("Last name", QLineEdit(), required=True),
            "birth_date": DateField("Birth date (day month year)", describe_birth_date),
            "gender": Field("Gender", PillChoice(GENDERS, None, "Gender"), required=True),
            "allergies": Field("Allergy status", RadioChoice(ALLERGY_STATUSES, "not_recorded"),
                               required=True),
            "allergy_list": Field("Which allergies?", TextArea(), "One per line", required=True),
            "phone": Field("Phone", QLineEdit()),
            "email": Field("Email", QLineEdit()),
            "address": Field("Street and number", QLineEdit()),
            "postcode": Field("Postcode", QLineEdit()),
            "city": Field("City", QLineEdit()),
            "doctor_id": Field("Doctor", Choice(doctors, first="No doctor yet")),
            "insurance": Field("Insurance", QLineEdit()),
            "blood_type": Field("Blood type", Choice([(t, t) for t in BLOOD_TYPES],
                                                     first="Not recorded")),
            "contact_name": Field("Name of the contact", QLineEdit()),
            "contact_relation": Field("Relation to the patient", QLineEdit()),
            "contact_phone": Field("Phone of the contact", QLineEdit()),
            "notes": Field("Notes for the reception", TextArea()),
        }
        # The list of allergies is there only when it is needed.
        recorded = self.fields["allergies"].control.buttons["recorded"]
        recorded.toggled.connect(self.fields["allergy_list"].setVisible)
        self.fields["allergy_list"].hide()

        content = QWidget()
        column = QVBoxLayout(content)
        column.setContentsMargins(0, 0, 8, 4)
        column.setSpacing(10)
        for heading, rows in SECTIONS:
            frame, layout = card()
            layout.setContentsMargins(22, 13, 22, 17)
            layout.setSpacing(9)
            layout.addWidget(text_label(heading, "section"))
            for names in rows:
                row = QHBoxLayout()
                row.setSpacing(20)
                for name in names:
                    row.addWidget(self.fields[name], 1)
                layout.addLayout(row)
            column.addWidget(frame)
        # Follow the order on the screen with the Tab key.
        controls = [field.control for field in self.fields.values()]
        for before, after in zip(controls, controls[1:]):
            QWidget.setTabOrder(before, after)
        self.setWidget(content)  # Qt deletes the previous form
        for name, field in self.fields.items():
            self.watch(name, field)
        self.changed.emit()

    def watch(self, name: str, field: Field) -> None:
        """React when a field changes, and check it when the user leaves it."""
        control = field.control
        if isinstance(control, QLineEdit):
            control.textChanged.connect(lambda _text: self.react())
            control.editingFinished.connect(lambda: self.check_one(name))
        elif isinstance(control, Choice):
            control.currentIndexChanged.connect(lambda _index: self.react())
        elif isinstance(control, TextArea):
            control.textChanged.connect(self.react)
        else:
            control.changed.connect(self.react)

    def errors(self) -> dict[str, str]:
        errors = patient_errors(self.data())
        if "allergies" in errors:  # the text box is what must be corrected
            errors["allergy_list"] = errors.pop("allergies")
        return errors

    def react(self) -> None:
        """Remove a message as soon as its field is right."""
        errors = self.errors()
        for name, field in self.fields.items():
            if name not in errors and field.error.text():
                field.clear_error()
        self.changed.emit()

    def check_one(self, name: str) -> None:
        """Say what is wrong with the field that the user just left."""
        errors = self.errors()
        if name in errors:
            self.fields[name].show_error(errors[name])

    def load(self, patient: dict) -> None:
        """Fill the form with a saved patient."""
        for name, field in self.fields.items():
            control = field.control
            if isinstance(control, (Choice, PillChoice)):
                control.select_value(patient[name])
            elif isinstance(control, QLineEdit) and name != "birth_date":
                control.setText(patient[name] or "")
        birth_date = date.fromisoformat(patient["birth_date"])
        self.fields["birth_date"].control.setText(display_date(birth_date))
        self.fields["notes"].control.setPlainText(patient["notes"] or "")
        self.fields["allergies"].control.select_value(patient["allergy_status"])
        self.fields["allergy_list"].control.setPlainText(patient["allergies"] or "")

    def data(self) -> dict:
        """Collect the form as data for add_patient() or update_patient()."""
        result = {}
        for name, field in self.fields.items():
            control = field.control
            if isinstance(control, QLineEdit):
                result[name] = control.text()
            elif isinstance(control, Choice):
                result[name] = control.currentData()
        result["gender"] = self.fields["gender"].control.value()
        result["birth_date"] = self.fields["birth_date"].value()
        result["notes"] = self.fields["notes"].control.toPlainText()
        result["allergy_status"] = self.fields["allergies"].control.value()
        # A list typed before another status was chosen is hidden: ignore it.
        result["allergies"] = (
            self.fields["allergy_list"].control.toPlainText().splitlines()
            if result["allergy_status"] == "recorded" else [])
        return result

    def check(self) -> str:
        """Show each error next to its field. Return a summary, or "" if all is well."""
        errors = self.errors()
        show_errors(self.fields, errors)
        if not errors:
            return ""
        show_first_error(self, self.fields, errors)
        return ("Not saved. Correct the field marked below." if len(errors) == 1
                else f"Not saved. Correct the {len(errors)} fields marked below.")
