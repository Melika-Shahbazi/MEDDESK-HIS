"""The window to book an appointment for one patient."""
from datetime import date, datetime, time

from PySide6.QtWidgets import (QDialog, QGridLayout, QHBoxLayout, QScrollArea,
                               QVBoxLayout, QWidget)

from meddesk.appointments import APPOINTMENT_TYPES, PRIORITIES, DoubleBooking, add_appointment
from meddesk.clock import display_date
from meddesk.config import CLINIC_TIME_ZONE
from meddesk.doctors import list_doctors
from meddesk.ui.form import Choice, DateField, Field, TextArea, show_errors, show_first_error
from meddesk.ui.widgets import Message, Wristband, button, text_label

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
# Every quarter of an hour, from 08:00 to 17:45. As text, because Qt would turn
# Python times into its own type.
START_TIMES = [f"{hour:02}:{minute:02}" for hour in range(8, 18) for minute in (0, 15, 30, 45)]


def describe_day(day: date) -> str:
    """Show the weekday too: it reveals a wrong date."""
    return f"{DAYS[day.weekday()]} {display_date(day)}"


class BookingDialog(QDialog):
    """Books for the patient on its wristband. That patient cannot change."""

    def __init__(self, parent, patient: dict):
        super().__init__(parent)
        self.patient = patient
        self.setWindowTitle("Book an appointment")
        self.resize(760, 780)

        wristband = Wristband()
        wristband.show_patient(patient)
        self.message = Message()
        doctors = [(f"{doctor['name']}, {doctor['department']}", doctor["doctor_id"])
                   for doctor in list_doctors()]
        self.fields = {
            "doctor": Field("Doctor", Choice(doctors, first="Choose"), required=True),
            "type": Field("Type", Choice([(t, t) for t in APPOINTMENT_TYPES], first="Choose"),
                          required=True),
            "day": DateField("Date", describe_day),
            "start": Field("Start", Choice([(t, t) for t in START_TIMES],
                                           first="Choose"), required=True),
            "minutes": Field("Length", Choice([(f"{m} minutes", m) for m in (15, 30, 45, 60)]),
                             required=True),
            "priority": Field("Priority", Choice([(text, code) for code, text in
                                                  PRIORITIES.items()]), required=True),
            "reason": Field("Reason", TextArea()),
            "notes": Field("Notes", TextArea()),
        }
        self.fields["doctor"].control.select_value(patient["doctor_id"])
        self.fields["minutes"].control.select_value(30)

        # Only the form scrolls. The wristband and the buttons always stay visible.
        form = QWidget()
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        grid = QGridLayout(form)
        grid.setContentsMargins(4, 4, 16, 4)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setHorizontalSpacing(28)
        grid.setVerticalSpacing(14)
        for position, field in enumerate(self.fields.values()):
            grid.addWidget(field, position // 2, position % 2)
        self.scroll.setWidget(form)

        buttons = QHBoxLayout()
        name = f"{patient['first_name']} {patient['last_name']}"
        self.save_button = button(f"Book for {name}", self.save, primary=True)
        buttons.addWidget(self.save_button)
        buttons.addWidget(button("Close without booking", self.reject))
        buttons.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        layout.addWidget(text_label("Book an appointment", "title"))
        layout.addWidget(wristband)
        layout.addWidget(self.message)
        layout.addWidget(self.scroll, 1)
        layout.addLayout(buttons)

    def errors(self) -> dict[str, str]:
        """Check the form. Return {field: how to fix it}."""
        errors = {}
        value = {name: field.control.currentData() for name, field in self.fields.items()
                 if isinstance(field.control, Choice)}
        if value["doctor"] is None:
            errors["doctor"] = "Choose a doctor."
        if value["type"] is None:
            errors["type"] = "Choose the type of appointment."
        if value["start"] is None:
            errors["start"] = "Choose the start time."
        day = self.fields["day"].value()
        now = datetime.now(CLINIC_TIME_ZONE)
        if day is None:
            errors["day"] = "Enter the date as day, month, year. Example: 11 01 2027."
        elif day < now.date():
            errors["day"] = "This date is in the past. Enter today or a later date."
        elif day == now.date() and value["start"] and time.fromisoformat(value["start"]) <= now.time():
            errors["start"] = "This time is already over. Choose a later time."
        return errors

    def save(self) -> None:
        errors = self.errors()
        if not errors:
            try:
                add_appointment(
                    self.patient["patient_id"], self.fields["doctor"].control.currentData(),
                    self.fields["day"].value(),
                    time.fromisoformat(self.fields["start"].control.currentData()),
                    self.fields["minutes"].control.currentData(),
                    self.fields["type"].control.currentData(),
                    priority=self.fields["priority"].control.currentData(),
                    reason=self.fields["reason"].control.toPlainText(),
                    notes=self.fields["notes"].control.toPlainText())
            except DoubleBooking as error:
                errors["start"] = str(error)
            except ValueError as error:
                self.message.show_text("alert", f"Not booked. {error}")
                return
        show_errors(self.fields, errors)
        if errors:
            self.message.show_text("alert", "Not booked. Correct what is marked below.")
            show_first_error(self.scroll, self.fields, errors)
        else:
            self.accept()

    def summary(self) -> str:
        """Describe the booking, for the message after it."""
        start = self.fields["start"].control.currentData()
        return f"{describe_day(self.fields['day'].value())} at {start}"
