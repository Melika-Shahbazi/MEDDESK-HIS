"""The page to register a new patient."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from meddesk.clock import display_date
from meddesk.patients import (ALLERGY_STATUSES, GENDERS, add_patient, allergy_names,
                              find_same_person, look_alike, patient_errors, search_patients)
from meddesk.ui.cards import CutCard
from meddesk.ui.layouts import ShrinkingArea
from meddesk.ui.patient_form import PatientForm, describe_birth_date
from meddesk.ui.theme import DARK_TEXT, OTHER_DEPARTMENT
from meddesk.ui.widgets import Message, TwoWeights, button, confirm, text_label


class CheckCard(CutCard):
    """Repeats what is typed, to read it aloud to the patient."""

    def __init__(self):
        super().__init__(OTHER_DEPARTMENT[0], "person")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 20, 26, 22)
        layout.setSpacing(0)
        for text, weight in (("Check with", 400), ("the patient", 700)):
            label = text_label(text)
            label.setStyleSheet(f"color: {DARK_TEXT}; font-size: 32px; font-weight: {weight};")
            layout.addWidget(label)
        self.values = {}
        for name in ("Name", "Birth date", "Gender", "Allergies"):
            label, self.values[name] = text_label(name), text_label()
            label.setStyleSheet(f"color: {DARK_TEXT}; font-size: 15px;")
            self.values[name].setStyleSheet(
                f"color: {DARK_TEXT}; font-size: 20px; font-weight: 600;")
            layout.addSpacing(8)
            layout.addWidget(label)
            layout.addWidget(self.values[name])
        # The last value stays out of the cut corner.
        self.values["Allergies"].setContentsMargins(0, 0, self.CUT, 0)

    def show_data(self, data: dict) -> None:
        birth_date, status = data["birth_date"], data["allergy_status"]
        names = ", ".join(allergy_names(data))
        texts = {
            "Name": f"{data['first_name'].strip() or '[first name]'} "
                    f"{data['last_name'].strip() or '[last name]'}",
            "Birth date": describe_birth_date(birth_date) if birth_date else "[birth date]",
            "Gender": GENDERS.get(data["gender"], "[gender]"),
            "Allergies": (names or "[which allergies]") if status == "recorded"
                         else ALLERGY_STATUSES[status],
        }
        for name, text in texts.items():
            self.values[name].setText(text)


class RegisterPage(QWidget):
    registered = Signal(int, str)  # patient number, message

    def __init__(self):
        super().__init__()
        heading = TwoWeights(38, 300, 700)
        heading.setWordWrap(False)
        heading.lowest = 52  # as high as the headings with a button beside them
        heading.show_parts("Register a", "New patient")
        top = QHBoxLayout()
        top.addWidget(heading)
        top.addStretch()
        demo = text_label("This is a demo: enter invented people only.", "muted")
        demo.setWordWrap(False)
        top.addWidget(demo)

        self.form = PatientForm()
        self.form.changed.connect(self.show_check)
        self.form.setMinimumWidth(810)  # room for the three allergy buttons
        self.card = CheckCard()
        self.message = Message()
        self.similar = Message()  # somebody with nearly the same name
        self.save_button = button("Register patient", self.save, primary=True,
                                  picture="add_person")
        self.save_button.setProperty("large", True)
        self.reason = text_label(role="muted")  # why the button does not work yet
        self.reason.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        right = QVBoxLayout()
        right.setSpacing(12)
        for widget in (ShrinkingArea(self.card), self.similar, self.message, self.save_button,
                       self.reason, button("Clear form", self.ask_to_clear)):
            right.addWidget(widget)
        right.addStretch()

        columns = QHBoxLayout()
        columns.setSpacing(24)
        columns.addWidget(self.form, 871)
        columns.addLayout(right, 473)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addLayout(columns, 1)
        self.show_check()

    def showEvent(self, event) -> None:  # Qt calls this when the page opens
        self.show_check()  # the list of patients may have changed
        super().showEvent(event)

    def show_check(self) -> None:
        """Repeat the data, and allow saving only when it is complete."""
        data = self.form.data()
        self.card.show_data(data)
        problems = list(patient_errors(data).values())
        self.reason.setText(problems[0] if problems else "")
        self.reason.setVisible(bool(problems))
        self.save_button.setEnabled(not problems)
        self.show_similar(data)

    def show_similar(self, data: dict) -> None:
        """Warn about a patient with nearly the same name, who may be the same person."""
        similar = []
        if data["first_name"].strip() and data["last_name"].strip():
            similar = [person for person in search_patients() if look_alike(person, data)]
        if not similar:
            self.similar.clear_text()
            return
        names = ", ".join(f"{person['first_name']} {person['last_name']} (ID "
                          f"{person['patient_id']})" for person in similar[:3])
        more = f" and {len(similar) - 3} more" if len(similar) > 3 else ""
        self.similar.show_text("warning", f"Similar name: {names}{more}. Is it the same person?")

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
