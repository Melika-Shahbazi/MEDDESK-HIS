"""The list of patients, with the details of the selected one.

Reception and doctors both use this page. Each sees only the buttons and tabs
of their role; the functions behind them check the role again.
"""
from datetime import date

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLineEdit, QScrollArea, QTabWidget,
                               QVBoxLayout, QWidget)

from meddesk.access import may
from meddesk.appointments import (OPEN_STATUSES, STATUSES, cancel_appointment,
                                  list_appointments)
from meddesk.clock import display_date, display_time
from meddesk.config import fhir_server, hl7_destination
from meddesk.fhir_transfer import check_can_send, send_demo_patient
from meddesk.hl7_inbox import check_can_send_hl7, last_sent, send_patient
from meddesk.notes import add_note, list_notes
from meddesk.patients import GENDERS, get_patient, link_for_patient, search_patients
from meddesk.pdf_export import export_patient_pdf
from meddesk.scans import list_scans, load_scan
from meddesk.ui.background import BackgroundTask
from meddesk.ui.booking_dialog import BookingDialog
from meddesk.ui.edit_dialog import EditDialog
from meddesk.ui.form import Field, TextArea
from meddesk.ui.scan_dialog import ScanDialog
from meddesk.ui.widgets import (Message, PersonList, Wristband, button, card, confirm, status,
                                text_label)

# How each appointment status looks
STATUS_KINDS = {"pending": "warning", "booked": "info", "fulfilled": "ok",
                "cancelled": "off", "noshow": "alert"}


def patient_name(patient: dict) -> str:
    return f"{patient['first_name']} {patient['last_name']}"


def scrolling_tab() -> tuple[QScrollArea, QVBoxLayout]:
    """Create a tab that scrolls. Return it with the layout to fill."""
    content = QWidget()
    layout = QVBoxLayout(content)
    layout.setContentsMargins(0, 16, 12, 4)
    layout.setSpacing(12)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(content)
    return area, layout


def empty_layout(layout) -> None:
    """Remove everything from a layout."""
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()  # deleteLater() waits: do not show it meanwhile
            item.widget().deleteLater()


class PatientsPage(QWidget):
    def __init__(self, title: str = "Patients"):
        super().__init__()
        self.patient = None  # the patient on the screen
        self.task = None     # the background work, if any
        self.drafts = {}     # patient number -> note that is not saved yet

        # Left: search and list
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _text: self.refresh())
        search_label = text_label("&Search by name or patient ID", "label")
        search_label.setTextFormat(Qt.TextFormat.AutoText)  # shows & as a shortcut
        search_label.setBuddy(self.search)
        self.count = text_label(role="muted")
        self.list = PersonList("Patients")
        self.list.itemSelectionChanged.connect(self.show_selected)

        left = QVBoxLayout()
        left.setSpacing(8)  # otherwise it takes the wide spacing of the page
        left.addWidget(text_label(title, "title"))
        left.addWidget(search_label)
        left.addWidget(self.search)
        left.addWidget(self.count)
        left.addWidget(self.list, 1)

        # Right: the wristband and the actions stay in place, the tabs scroll
        self.message = Message()
        self.wristband = Wristband()
        self.empty = text_label("Select a patient in the list.", "muted")
        self.actions = QWidget()
        action_rows = QVBoxLayout(self.actions)  # two rows leave room for the list
        action_rows.setContentsMargins(0, 0, 0, 0)
        action_rows.setSpacing(8)
        first_row, second_row = QHBoxLayout(), QHBoxLayout()
        action_rows.addLayout(first_row)
        action_rows.addLayout(second_row)
        self.book_button = button("Book appointment", self.book, primary=True, picture="calendar")
        self.edit_button = button("Edit", self.edit, picture="edit")
        self.pdf_button = button("Save PDF", self.save_pdf, picture="save")
        self.send_button = button("Send to FHIR server", self.send, picture="server")
        self.hl7_button = button("Send HL7 message", self.send_hl7, picture="message")
        for row, item, action in [
                (first_row, self.book_button, "book appointment"),
                (first_row, self.edit_button, "edit patient"),
                (first_row, self.pdf_button, "save PDF"),
                (second_row, self.send_button, "use FHIR server"),
                (second_row, self.hl7_button, "use HL7")]:
            row.addWidget(item)
            item.setVisible(may(action))
        first_row.addStretch()
        second_row.addStretch()

        self.tabs = QTabWidget()
        self.tabs.setAccessibleName("Patient details")
        overview, overview_layout = scrolling_tab()
        self.cards = QHBoxLayout()
        self.cards.setSpacing(16)
        overview_layout.addLayout(self.cards)
        overview_layout.addStretch()
        self.tabs.addTab(overview, "Overview")
        self.appointments_tab, appointments_layout = scrolling_tab()
        self.appointments = QVBoxLayout()  # one card per appointment
        self.appointments.setSpacing(10)
        appointments_layout.addLayout(self.appointments)
        appointments_layout.addStretch()
        self.tabs.addTab(self.appointments_tab, "Appointments")
        self.note = None
        if may("read notes"):
            self.tabs.addTab(self.build_notes_tab(), "Clinical notes")
        self.scans_tab = None
        if may("read scans"):
            self.scans_tab, scans_layout = scrolling_tab()
            self.scans = QVBoxLayout()  # one card per scan
            self.scans.setSpacing(10)
            scans_layout.addLayout(self.scans)
            scans_layout.addStretch()
            self.tabs.addTab(self.scans_tab, "Scans")

        right = QVBoxLayout()
        right.setSpacing(12)
        right.addWidget(self.wristband)
        right.addWidget(self.message)
        right.addWidget(self.actions)
        right.addWidget(self.empty)
        right.addWidget(self.tabs, 1)
        right.addStretch()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(28)
        layout.addLayout(left, 2)
        layout.addLayout(right, 4)
        self.refresh()

    def build_notes_tab(self) -> QWidget:
        """Create the tab for doctors: write a note, and read the earlier ones."""
        area, layout = scrolling_tab()
        self.note = Field("New note", TextArea(), required=True)
        self.note_button = button("Save note", self.save_note, primary=True)
        row = QHBoxLayout()
        row.addWidget(self.note_button)
        row.addWidget(text_label("A saved note cannot be changed or deleted.", "muted"), 1)
        self.notes = QVBoxLayout()
        self.notes.setSpacing(10)
        layout.addWidget(self.note)
        layout.addLayout(row)
        layout.addLayout(self.notes)
        layout.addStretch()
        return area

    def refresh(self) -> None:
        """Fill the list again, and keep the selected patient if possible."""
        selected = self.patient["patient_id"] if self.patient else None
        patients = search_patients(self.search.text())

        self.list.blockSignals(True)  # do not react while the list is filled
        self.list.clear()
        for patient in patients:
            born = display_date(date.fromisoformat(patient["birth_date"]))
            item = self.list.add_person(
                patient["patient_id"], f"{patient['last_name']}, {patient['first_name']}",
                f"Born {born}", f"ID {patient['patient_id']}")
            if patient["patient_id"] == selected:
                self.list.setCurrentItem(item)
        self.list.blockSignals(False)

        if patients:
            self.count.setText(f"{len(patients)} patient{'s' if len(patients) > 1 else ''}")
        elif self.search.text().strip():
            self.count.setText("No patient matches. Check the spelling, or clear the search.")
        elif may("register patient"):
            self.count.setText("No patients yet. Register one, or add invented ones "
                               "with: python -m meddesk.demo_data")
        else:
            self.count.setText("No patients yet. A patient appears here when they are "
                               "registered with you, or have an appointment with you.")
        self.show_selected()

    def show_selected(self) -> None:
        """Show the patient of the highlighted row, or the empty state."""
        number = self.list.selected_value()
        previous = self.patient["patient_id"] if self.patient else None
        if previous != number:
            self.message.clear_text()  # it was about another patient
            self.keep_draft(previous)
        self.patient = get_patient(number) if number is not None else None
        shown = self.patient is not None
        for widget in (self.wristband, self.tabs, self.actions):
            widget.setVisible(shown)
        self.empty.setVisible(not shown)
        if shown:
            self.wristband.show_patient(self.patient)
            self.show_details()
            self.show_appointments()
            if self.note is not None:
                self.show_notes(new_patient=previous != number)
            if self.scans_tab is not None:
                self.show_scans()

    def show_details(self) -> None:
        empty_layout(self.cards)
        patient = self.patient
        address = ", ".join(part for part in (
            patient["address"], patient["postcode"], patient["city"]) if part)
        contact = ", ".join(part for part in (
            patient["contact_name"], patient["contact_relation"], patient["contact_phone"]) if part)
        # An invisible space (U+200B) lets a long address continue on the next line.
        email = (patient["email"] or "").replace("@", "\u200b@")
        care = [("Doctor", patient["doctor_name"]), ("Insurance", patient["insurance"]),
                ("Blood type", patient["blood_type"]),
                ("Notes from the reception", patient["notes"])]
        if may("use FHIR server"):
            server_id = link_for_patient(fhir_server(), patient["patient_id"])
            care.append(("FHIR server", f"Known there with id {server_id}" if server_id
                         else "Not linked"))
        if may("use HL7"):
            sent = last_sent(patient["patient_id"])
            care.append(("Last HL7 message", f"{display_time(sent['at'])}: {sent['status']}"
                         if sent else "None sent"))
        for heading, facts in [
            ("Personal details", [("Gender", GENDERS[patient["gender"]]),
                                  ("Phone", patient["phone"]), ("Email", email),
                                  ("Address", address), ("Emergency contact", contact)]),
            ("Care", care),
        ]:
            frame, layout = card()
            layout.addWidget(text_label(heading, "heading"))
            for label, value in facts:
                pair = QVBoxLayout()
                pair.setSpacing(0)
                pair.addWidget(text_label(label, "muted"))
                pair.addWidget(text_label(value or "Not recorded"))
                layout.addLayout(pair)
            layout.addStretch()
            self.cards.addWidget(frame, 1)

    def show_appointments(self) -> None:
        """Show one card per appointment. Open ones have a Cancel button."""
        empty_layout(self.appointments)
        appointments = list_appointments(self.patient["patient_id"])
        self.tabs.setTabText(1, f"Appointments ({len(appointments)})")
        for appointment in appointments:
            frame, layout = card()
            row = QHBoxLayout()
            row.setSpacing(12)
            text = QVBoxLayout()
            text.setSpacing(2)
            time = display_time(appointment["start_at"])
            text.addWidget(text_label(time, "heading"))
            text.addWidget(text_label(
                f"{appointment['appointment_type']} with {appointment['doctor_name']}"))
            row.addLayout(text, 1)
            row.addWidget(status(STATUS_KINDS[appointment["status"]],
                                 STATUSES[appointment["status"]]), 0,
                          Qt.AlignmentFlag.AlignVCenter)
            if appointment["status"] in OPEN_STATUSES and may("cancel appointment"):
                cancel = button("Cancel", lambda a=appointment: self.cancel(a), danger=True)
                cancel.setAccessibleName(f"Cancel appointment of {time}")
                row.addWidget(cancel)
            layout.addLayout(row)
            self.appointments.addWidget(frame)
        if not appointments:
            self.appointments.addWidget(text_label("No appointments yet.", "muted"))

    def show_notes(self, new_patient: bool) -> None:
        """Show the notes of the patient, and the draft that belongs to them."""
        number = self.patient["patient_id"]
        if new_patient:
            self.note.clear_error()
            self.note.label.setText(f"New note for {patient_name(self.patient)}")
            self.note.control.setAccessibleName(self.note.label.text())
            self.note.control.setPlainText(self.drafts.pop(number, ""))
        empty_layout(self.notes)
        notes = list_notes(number)
        self.tabs.setTabText(2, f"Clinical notes ({len(notes)})")
        for note in notes:
            frame, layout = card()
            layout.setSpacing(4)
            layout.addWidget(text_label(
                f"{display_time(note['written_at'])}, {note['doctor_name']}", "muted"))
            layout.addWidget(text_label(note["text"]))
            self.notes.addWidget(frame)
        if not notes:
            self.notes.addWidget(text_label("No notes yet.", "muted"))

    def show_scans(self) -> None:
        """Show one card per scan, with a button to open it."""
        empty_layout(self.scans)
        scans = list_scans(self.patient["patient_id"])
        self.tabs.setTabText(self.tabs.indexOf(self.scans_tab), f"Scans ({len(scans)})")
        for scan in scans:
            taken = display_date(date.fromisoformat(scan["taken_on"]))
            frame, layout = card()
            row = QHBoxLayout()
            text = QVBoxLayout()
            text.setSpacing(2)
            text.addWidget(text_label(scan["description"], "heading"))
            text.addWidget(text_label(f"Taken on {taken}"))
            row.addLayout(text, 1)
            view = button("Open scan", lambda s=scan: self.open_scan(s), picture="scan")
            view.setAccessibleName(f"Open {scan['description']} of {taken}")
            row.addWidget(view)
            layout.addLayout(row)
            self.scans.addWidget(frame)
        if not scans:
            self.scans.addWidget(text_label("No scans yet.", "muted"))

    def open_scan(self, scan: dict) -> None:
        """Open the viewer for one scan of the patient on the screen."""
        try:
            loaded = load_scan(scan["scan_id"], self.patient)
        except ValueError as error:
            self.message.show_text("alert", str(error))
            return
        self.message.clear_text()
        ScanDialog(self, self.patient, loaded).exec()

    def keep_draft(self, number: int | None) -> None:
        """Keep an unsaved note with its own patient, when another one is opened.

        Otherwise the text could be saved for the wrong patient.
        """
        if number is None or self.note is None:
            return
        text = self.note.control.toPlainText()
        if text.strip():
            self.drafts[number] = text
        self.note.control.clear()

    def unsaved(self) -> bool:
        """Return True if a note was typed and not saved."""
        return bool(self.drafts) or (
            self.note is not None and bool(self.note.control.toPlainText().strip()))

    def save_note(self) -> None:
        """Save the note, after a confirmation that names the patient."""
        text, name = self.note.control.toPlainText(), patient_name(self.patient)
        if not text.strip():
            self.note.show_error("Write the note first.")
            self.note.control.setFocus()
            return
        self.note.clear_error()
        if not confirm(self, "Save note",
                       f"Save this note for {name}, ID {self.patient['patient_id']}?\n\n"
                       "It cannot be changed or deleted afterwards.", f"Save for {name}",
                       keep="Keep editing"):
            return
        try:
            add_note(self.patient["patient_id"], text)
        except ValueError as error:
            self.message.show_text("alert", f"Not saved. {error}")
            return
        self.note.control.clear()
        self.show_notes(new_patient=False)
        self.message.show_text("ok", f"Note saved for {name}.")

    def book(self) -> None:
        """Open the booking window for the patient on the screen."""
        dialog = BookingDialog(self, self.patient)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            self.tabs.setCurrentWidget(self.appointments_tab)
            self.message.show_text(
                "ok", f"Booked for {patient_name(self.patient)}: {dialog.summary()}.")

    def edit(self) -> None:
        """Open the window to edit the patient on the screen."""
        dialog = EditDialog(self, self.patient)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            name = patient_name(self.patient) if self.patient else dialog.name
            self.message.show_text("ok", f"The changes to {name} were saved.")

    def cancel(self, appointment: dict) -> None:
        """Cancel one appointment, after a confirmation."""
        what = f"{display_time(appointment['start_at'])} with {appointment['doctor_name']}"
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
        except (OSError, ValueError) as error:  # for example a full disk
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
        self.start_sending(name, send_demo_patient, patient["patient_id"],
                           "is now on the server, with id")

    def send_hl7(self) -> None:
        """Send an HL7 message about the patient on the screen, after a confirmation."""
        try:
            patient = check_can_send_hl7(self.patient["patient_id"])
        except ValueError as error:
            self.message.show_text("warning", str(error))
            return
        name = patient_name(patient)
        born = display_date(date.fromisoformat(patient["birth_date"]))
        host, port = hl7_destination()
        if not confirm(self, "Send HL7 message",
                       f"Send {name}, born {born}, ID {patient['patient_id']}, "
                       f"to {host}:{port}?\n\nThe message has the name, birth date, gender, "
                       "contact details and emergency contact. Allergies and appointments are "
                       "not sent.", f"Send {name}"):
            return
        self.start_sending(name, send_patient, patient["patient_id"], "was")

    def start_sending(self, name: str, function, patient_id: int, words: str) -> None:
        """Send in the background. The success message is: name, words, result."""
        self.send_button.setEnabled(False)
        self.hl7_button.setEnabled(False)
        self.message.show_text("info", f"Sending {name}...")
        self.task = BackgroundTask(function, patient_id)
        # The messages name the patient, because another one may be open by then.
        self.task.succeeded.connect(
            lambda result: self.finish("ok", f"{name} {words} {result}."))
        self.task.failed.connect(lambda text: self.finish("alert", f"{name}: {text}"))
        self.task.start()

    def finish(self, kind: str, text: str) -> None:
        self.task.wait()  # the thread must be over before we let go of it
        self.task = None
        self.send_button.setEnabled(True)
        self.hl7_button.setEnabled(True)
        self.refresh()
        self.message.show_text(kind, text)
