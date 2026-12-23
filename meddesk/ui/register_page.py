"""The form to register a new patient."""
from datetime import date

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLineEdit, QScrollArea,
                               QVBoxLayout, QWidget)

from meddesk.clock import age_on, clinic_today, display_date
from meddesk.doctors import list_doctors
from meddesk.patients import (ALLERGY_STATUSES, GENDERS, add_patient, find_same_person,
                              patient_errors)
from meddesk.ui.form import (Choice, DateField, Field, RadioChoice, TextArea,
                             show_errors, show_first_error)
from meddesk.ui.widgets import Message, button, confirm, text_label

BLOOD_TYPES = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]


def describe_birth_date(day: date) -> str:
    """Show the date with the age, which reveals a wrong year at once."""
    if day > clinic_today():
        return f"{display_date(day)}, in the future"
    return f"{display_date(day)}, {age_on(day, clinic_today())} years old"


class RegisterPage(QWidget):
    registered = Signal(int, str)  # patient number, message

    def __init__(self):
        super().__init__()
        self.message = Message()
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)

        buttons = QHBoxLayout()
        buttons.addWidget(button("Register patient", self.save, primary=True))
        buttons.addWidget(button("Clear form", self.ask_to_clear))
        buttons.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(10)
        layout.addWidget(text_label("Register a patient", "title"))
        layout.addWidget(text_label("This is a demo: enter invented people only.", "muted"))
        layout.addWidget(self.message)
        layout.addWidget(self.scroll, 1)
        layout.addLayout(buttons)
        self.build_form()

    def build_form(self) -> None:
        """Create an empty form. Also used to clear it: nothing can stay behind."""
        doctors = [(f"{doctor['name']}, {doctor['department']}", doctor["doctor_id"])
                   for doctor in list_doctors()]
        self.fields = {
            "first_name": Field("First name", QLineEdit(), required=True),
            "last_name": Field("Last name", QLineEdit(), required=True),
            "birth_date": DateField("Birth date", describe_birth_date),
            "gender": Field("Gender", Choice([(text, code) for code, text in GENDERS.items()],
                                             first="Choose"), required=True),
            "allergies": Field("Allergies", RadioChoice(ALLERGY_STATUSES, "not_recorded"),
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
            "notes": Field("Notes", TextArea()),
        }
        # The list of allergies is there only when it is needed.
        recorded = self.fields["allergies"].control.buttons["recorded"]
        recorded.toggled.connect(self.fields["allergy_list"].setVisible)
        self.fields["allergy_list"].hide()

        # Each section: a heading, then its fields in rows of two
        sections = [
            ("Who is it?", ["first_name", "last_name", "birth_date", "gender"]),
            ("Allergies", ["allergies", "allergy_list"]),
            ("Contact details", ["phone", "email", "address", "postcode", "city"]),
            ("Care", ["doctor_id", "insurance", "blood_type"]),
            ("Emergency contact", ["contact_name", "contact_relation", "contact_phone"]),
            ("Other", ["notes"]),
        ]
        form = QWidget()
        grid = QGridLayout(form)
        grid.setContentsMargins(4, 4, 16, 4)
        grid.setHorizontalSpacing(28)
        grid.setVerticalSpacing(14)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        row = 0
        for heading, names in sections:
            grid.addWidget(text_label(heading, "heading"), row, 0, 1, 2)
            row += 1
            for position, name in enumerate(names):
                grid.addWidget(self.fields[name], row + position // 2, position % 2)
            row += (len(names) + 1) // 2
        # Follow the order on the screen with the Tab key.
        controls = [field.control for field in self.fields.values()]
        for before, after in zip(controls, controls[1:]):
            QWidget.setTabOrder(before, after)
        self.scroll.setWidget(form)  # Qt deletes the previous form

    def data(self) -> dict:
        """Collect the form as data for patients.add_patient()."""
        result = {}
        for name, field in self.fields.items():
            control = field.control
            if isinstance(control, QLineEdit):
                result[name] = control.text()
            elif isinstance(control, Choice):
                result[name] = control.currentData()
        result["birth_date"] = self.fields["birth_date"].value()
        result["notes"] = self.fields["notes"].control.toPlainText()
        result["allergy_status"] = self.fields["allergies"].control.value()
        # A list typed before another status was chosen is hidden: ignore it.
        result["allergies"] = (
            self.fields["allergy_list"].control.toPlainText().splitlines()
            if result["allergy_status"] == "recorded" else [])
        return result

    def save(self) -> None:
        data = self.data()
        errors = patient_errors(data)
        if "allergies" in errors:  # the text box is what must be corrected
            errors["allergy_list"] = errors.pop("allergies")
        show_errors(self.fields, errors)
        if errors:
            count = len(errors)
            self.message.show_text("alert", "Not saved. Correct the field marked below." if count == 1
                                   else f"Not saved. Correct the {count} fields marked below.")
            show_first_error(self.scroll, self.fields, errors)
            return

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
        self.build_form()

    def ask_to_clear(self) -> None:
        if confirm(self, "Clear form", "Remove everything you typed in this form?", "Clear form"):
            self.clear()
            self.fields["first_name"].control.setFocus()
