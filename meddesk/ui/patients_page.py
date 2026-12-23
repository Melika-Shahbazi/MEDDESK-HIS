"""The list of patients, with the details of the selected one."""
from datetime import date, datetime

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QFormLayout, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QScrollArea, QVBoxLayout, QWidget)

from meddesk.appointments import (OPEN_STATUSES, STATUSES, cancel_appointment,
                                  list_appointments)
from meddesk.clock import display_date
from meddesk.config import fhir_server
from meddesk.fhir_transfer import check_can_send, send_demo_patient
from meddesk.patients import GENDERS, get_patient, link_for_patient, search_patients
from meddesk.pdf_export import export_patient_pdf
from meddesk.ui.background import BackgroundTask
from meddesk.ui.booking_dialog import BookingDialog
from meddesk.ui.widgets import Message, Wristband, button, confirm, text_label


def appointment_time(appointment: dict) -> str:
    start = datetime.fromisoformat(appointment["start_at"])
    return f"{display_date(start.date())} at {start:%H:%M}"


def patient_name(patient: dict) -> str:
    return f"{patient['first_name']} {patient['last_name']}"


class PatientsPage(QWidget):
    def __init__(self):
        super().__init__()
        self.patient = None  # the patient on the screen
        self.task = None     # the background work, if any

        # Left: search and list
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _text: self.refresh())
        search_label = text_label("&Search by name or patient ID")
        search_label.setTextFormat(Qt.TextFormat.AutoText)  # shows & as a shortcut
        search_label.setBuddy(self.search)
        self.count = text_label(role="muted")
        self.list = QListWidget()
        self.list.setAccessibleName("Patients")
        self.list.setWordWrap(True)
        self.list.itemSelectionChanged.connect(self.show_selected)

        left = QVBoxLayout()
        left.setSpacing(8)  # otherwise it takes the wide spacing of the page
        left.addWidget(text_label("Patients", "title"))
        left.addWidget(search_label)
        left.addWidget(self.search)
        left.addWidget(self.count)
        left.addWidget(self.list, 1)

        # Right: the wristband stays in place, the details below it scroll
        self.message = Message()
        self.wristband = Wristband()
        self.empty = text_label("Select a patient in the list.", "muted")
        self.details = QFormLayout()
        self.details.setVerticalSpacing(10)
        self.details.setHorizontalSpacing(24)
        self.appointments = QVBoxLayout()  # one row per appointment
        self.appointments.setSpacing(8)
        self.actions = QWidget()
        action_row = QHBoxLayout(self.actions)
        action_row.setContentsMargins(0, 0, 0, 0)
        self.book_button = button("Book appointment", self.book, primary=True)
        self.pdf_button = button("Save PDF", self.save_pdf)
        self.send_button = button("Send to FHIR server", self.send)
        for item in (self.book_button, self.pdf_button, self.send_button):
            action_row.addWidget(item)
        action_row.addStretch()
        detail_widget = QWidget()
        detail_layout = QVBoxLayout(detail_widget)
        detail_layout.setContentsMargins(0, 12, 0, 0)
        detail_layout.addLayout(self.details)
        detail_layout.addSpacing(12)
        detail_layout.addWidget(text_label("Appointments", "heading"))
        detail_layout.addLayout(self.appointments)
        detail_layout.addStretch()
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(detail_widget)
        self.scroll.setAccessibleName("Patient details")

        right = QVBoxLayout()
        right.setSpacing(10)
        right.addWidget(self.wristband)
        right.addWidget(self.message)
        right.addWidget(self.empty)
        right.addWidget(self.scroll, 1)
        right.addWidget(self.actions)
        right.addStretch()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(28)
        layout.addLayout(left, 2)
        layout.addLayout(right, 3)
        self.refresh()

    def refresh(self) -> None:
        """Fill the list again, and keep the selected patient if possible."""
        selected = self.patient["patient_id"] if self.patient else None
        patients = search_patients(self.search.text())

        self.list.blockSignals(True)  # do not react while the list is filled
        self.list.clear()
        for patient in patients:
            born = display_date(date.fromisoformat(patient["birth_date"]))
            item = QListWidgetItem(f"{patient['last_name']}, {patient['first_name']}\n"
                                   f"Born {born}, ID {patient['patient_id']}")
            item.setData(Qt.ItemDataRole.UserRole, patient["patient_id"])
            self.list.addItem(item)
            if patient["patient_id"] == selected:
                self.list.setCurrentItem(item)
        self.list.blockSignals(False)

        if patients:
            self.count.setText(f"{len(patients)} patient{'s' if len(patients) > 1 else ''}")
        elif self.search.text().strip():
            self.count.setText("No patient matches. Check the spelling, or clear the search.")
        else:
            self.count.setText("No patients yet. Register one, or add invented ones "
                               "with: python -m meddesk.demo_data")
        self.show_selected()

    def show_selected(self) -> None:
        """Show the patient of the highlighted row, or the empty state.

        Not currentItem(): Qt also sets it when nobody chose a row.
        """
        items = self.list.selectedItems()
        number = items[0].data(Qt.ItemDataRole.UserRole) if items else None
        if self.patient is None or self.patient["patient_id"] != number:
            self.message.clear_text()  # it was about another patient
        self.patient = get_patient(number) if number is not None else None
        shown = self.patient is not None
        for widget in (self.wristband, self.scroll, self.actions):
            widget.setVisible(shown)
        self.empty.setVisible(not shown)
        if shown:
            self.wristband.show_patient(self.patient)
            self.show_details()
            self.show_appointments()

    def show_details(self) -> None:
        while self.details.rowCount():
            self.details.removeRow(0)
        patient = self.patient
        address = ", ".join(part for part in (
            patient["address"], patient["postcode"], patient["city"]) if part)
        contact = ", ".join(part for part in (
            patient["contact_name"], patient["contact_relation"], patient["contact_phone"]) if part)
        server_id = link_for_patient(fhir_server(), patient["patient_id"])
        for label, value in [
            ("Gender", GENDERS[patient["gender"]]),
            ("Phone", patient["phone"]),
            ("Email", patient["email"]),
            ("Address", address),
            ("Emergency contact", contact),
            ("Doctor", patient["doctor_name"]),
            ("Insurance", patient["insurance"]),
            ("Blood type", patient["blood_type"]),
            ("Notes", patient["notes"]),
            ("FHIR server", f"Known there with id {server_id}" if server_id else "Not linked"),
        ]:
            name = text_label(label, "muted")
            name.setAlignment(Qt.AlignmentFlag.AlignTop)
            self.details.addRow(name, text_label(value or "Not recorded"))

    def show_appointments(self) -> None:
        """Show one row per appointment. Open ones have a Cancel button."""
        while self.appointments.count():
            self.appointments.takeAt(0).widget().deleteLater()
        appointments = list_appointments(self.patient["patient_id"])
        for appointment in appointments:
            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(text_label(
                f"{appointment_time(appointment)}: {STATUSES[appointment['status']]}\n"
                f"{appointment['appointment_type']} with {appointment['doctor_name']}"), 1)
            if appointment["status"] in OPEN_STATUSES:
                cancel = button("Cancel", lambda a=appointment: self.cancel(a))
                cancel.setAccessibleName(f"Cancel appointment of {appointment_time(appointment)}")
                layout.addWidget(cancel)
            self.appointments.addWidget(row)
        if not appointments:
            self.appointments.addWidget(text_label("No appointments yet.", "muted"))

    def book(self) -> None:
        """Open the booking window for the patient on the screen."""
        dialog = BookingDialog(self, self.patient)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            self.message.show_text(
                "ok", f"Booked for {patient_name(self.patient)}: {dialog.summary()}.")

    def cancel(self, appointment: dict) -> None:
        """Cancel one appointment, after a confirmation."""
        what = f"{appointment_time(appointment)} with {appointment['doctor_name']}"
        if not confirm(self, "Cancel appointment",
                       f"Cancel the appointment of {appointment['patient_name']}, "
                       f"ID {appointment['patient_id']}, on {what}?",
                       "Cancel this appointment", keep="Keep it"):
            return
        try:
            cancel_appointment(appointment["appointment_id"])
        except ValueError as error:
            self.message.show_text("alert", str(error))
            return
        self.refresh()
        self.message.show_text(
            "ok", f"Cancelled for {appointment['patient_name']}: {what}.")

    def save_pdf(self) -> None:
        """Save the summary of the patient on the screen, and open it."""
        name, number = patient_name(self.patient), self.patient["patient_id"]
        if not confirm(self, "Save PDF",
                       f"Save a PDF summary of {name}, ID {number}?\n\n"
                       "The file is not protected: everyone who can open it can read it.",
                       f"Save PDF of {name}"):
            return
        try:
            path = export_patient_pdf(number)
        except OSError as error:  # for example a full disk
            self.message.show_text("alert", f"The PDF was not saved: {error}")
            return
        self.message.show_text("ok", f"PDF of {name} saved: {path}")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def show_patient(self, patient_id: int, message: str) -> None:
        """Open one patient, with a message. Used after a registration or import."""
        self.search.clear()
        self.refresh()
        for row in range(self.list.count()):
            if self.list.item(row).data(Qt.ItemDataRole.UserRole) == patient_id:
                self.list.setCurrentRow(row)
        self.message.show_text("ok", message)
        self.list.setFocus()

    def send(self) -> None:
        """Send the patient on the screen, after a confirmation."""
        try:
            patient = check_can_send(self.patient["patient_id"])
        except ValueError as error:
            self.message.show_text("warning", str(error))
            return
        name = patient_name(patient)
        born = display_date(date.fromisoformat(patient["birth_date"]))
        if not confirm(self, "Send patient",
                       f"Send {name}, born {born}, ID {patient['patient_id']}, to\n"
                       f"{fhir_server()}?\n\n"
                       "If this is a public server, everyone can read the record. "
                       "Allergies and appointments are not sent.", f"Send {name}"):
            return
        self.send_button.setEnabled(False)
        self.message.show_text("info", f"Sending {name}...")
        self.task = BackgroundTask(send_demo_patient, patient["patient_id"])
        # The messages name the patient, because another one may be open by then.
        self.task.succeeded.connect(
            lambda server_id: self.finish("ok", f"{name} is now on the server, with id {server_id}."))
        self.task.failed.connect(lambda text: self.finish("alert", f"{name}: {text}"))
        self.task.start()

    def finish(self, kind: str, text: str) -> None:
        self.task.wait()  # the thread must be over before we let go of it
        self.task = None
        self.send_button.setEnabled(True)
        self.refresh()
        self.message.show_text(kind, text)
