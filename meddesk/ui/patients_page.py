"""The list of patients, with the details of the selected one.

Reception and doctors both use this page. Each sees only the buttons and tabs
of their role; the functions behind them check the role again.
"""
from datetime import date

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QGridLayout, QHBoxLayout, QLineEdit, QScrollArea,
                               QVBoxLayout, QWidget)

from meddesk.access import may
from meddesk.appointments import OPEN_STATUSES, cancel_appointment, list_appointments
from meddesk.clock import display_date, display_time
from meddesk.config import fhir_server, hl7_destination
from meddesk.doctors import own_department
from meddesk.fhir_transfer import check_can_send, send_demo_patient
from meddesk.hl7_inbox import check_can_send_hl7, last_sent, send_patient
from meddesk.notes import add_note, list_notes
from meddesk.patients import (GENDERS, get_patient, link_for_patient, look_alikes,
                              search_patients)
from meddesk.pdf_export import export_patient_pdf
from meddesk.scans import list_scans, load_scan
from meddesk.ui.background import BackgroundTask
from meddesk.ui.cards import (ActionButton, DepartmentPicture, DetailTile, appointment_card,
                              note_card)
from meddesk.ui.booking_dialog import BookingDialog
from meddesk.ui.edit_dialog import EditDialog
from meddesk.ui.form import Field, TextArea
from meddesk.ui.scan_dialog import ScanDialog
from meddesk.ui.widgets import (Message, PersonList, PillTabs, TwoWeights, Wristband, button, card,
                                confirm, text_label)

# How each appointment status looks
STATUS_KINDS = {"pending": "warning", "booked": "info", "fulfilled": "ok",
                "cancelled": "off", "noshow": "alert"}


def patient_name(patient: dict) -> str:
    return f"{patient['first_name']} {patient['last_name']}"


def scrolling_tab() -> tuple[QScrollArea, QVBoxLayout]:
    """Create a tab that scrolls. Return it with the layout to fill."""
    content = QWidget()
    layout = QVBoxLayout(content)
    layout.setContentsMargins(0, 0, 6, 4)
    layout.setSpacing(12)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(content)
    area.setMinimumHeight(1)  # in a low window this gives way, never the wristband
    return area, layout


def empty_layout(layout) -> None:
    """Remove everything from a layout."""
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()  # deleteLater() waits: do not show it meanwhile
            item.widget().deleteLater()


class PatientsPage(QWidget):
    register = Signal()  # the reception wants to register somebody

    def __init__(self, area: str = "Reception", title: str = "Patients"):
        """area is the light first word of the heading."""
        super().__init__()
        self.patient = None  # the patient on the screen
        self.task = None     # the background work, if any
        self.drafts = {}     # patient number -> note that is not saved yet

        # Top: heading, search, and the button for a new patient
        heading = TwoWeights(38, 300, 700)
        heading.setWordWrap(False)
        heading.show_parts(area, title)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(342)
        self.search.textChanged.connect(lambda _text: self.refresh())
        search_label = text_label("&Search name or ID", "label")
        search_label.setTextFormat(Qt.TextFormat.AutoText)  # shows & as a shortcut
        search_label.setWordWrap(False)
        search_label.setBuddy(self.search)
        top = QHBoxLayout()
        top.setSpacing(14)
        top.addWidget(heading)
        top.addStretch(1)
        top.addWidget(search_label)
        top.addWidget(self.search, 2)
        if may("register patient"):
            top.addWidget(button("Register patient", self.register.emit, primary=True,
                                 picture="add_person"))

        # Left: the list
        self.count = text_label(role="heading")
        self.nobody, nobody_layout = card()  # shown when the list is empty
        self.nobody_text = text_label()
        nobody_layout.addWidget(self.nobody_text)
        self.nobody.hide()
        self.list = PersonList("Patients")
        self.list.itemSelectionChanged.connect(self.show_selected)
        left = QVBoxLayout()
        left.setSpacing(8)
        left.addWidget(self.count)
        left.addWidget(self.nobody)
        left.addWidget(self.list, 1)

        # Middle: the wristband and the actions stay in place, the rest scrolls
        self.message = Message()
        self.wristband = Wristband()
        self.empty, empty_layout_ = card()
        empty_layout_.addWidget(text_label("Select a patient in the list."))
        self.actions = QWidget()
        action_row = QHBoxLayout(self.actions)
        action_row.setContentsMargins(0, 0, 0, 0)
        action_row.setSpacing(8)
        self.book_button = ActionButton("Book appointment", "calendar", self.book, primary=True)
        self.edit_button = ActionButton("Edit details", "edit", self.edit)
        self.pdf_button = ActionButton("Save PDF", "download_pdf", self.save_pdf)
        self.send_button = ActionButton("Send to FHIR", "fhir_server", self.send)
        self.hl7_button = ActionButton("Send HL7", "message", self.send_hl7)
        for item, action in [(self.book_button, "book appointment"),
                             (self.edit_button, "edit patient"), (self.pdf_button, "edit patient"),
                             (self.send_button, "use FHIR server"), (self.hl7_button, "use HL7")]:
            action_row.addWidget(item)
            item.setVisible(may(action))

        self.details_area, details_layout = scrolling_tab()
        self.details = QGridLayout()  # two columns of facts
        self.details.setSpacing(8)
        self.details.setColumnStretch(0, 1)
        self.details.setColumnStretch(1, 1)
        details_layout.addLayout(self.details)
        details_layout.addStretch()
        self.appointments_area, appointments_layout = scrolling_tab()
        self.appointments = QGridLayout()  # one card per appointment
        self.appointments.setSpacing(12)
        appointments_layout.addLayout(self.appointments)
        appointments_layout.addStretch()

        middle = QVBoxLayout()
        middle.setSpacing(14)
        middle.addWidget(self.wristband)
        if may("edit patient"):
            middle.addWidget(self.actions)
        middle.addWidget(self.message)
        middle.addWidget(self.empty)
        columns = QHBoxLayout()
        columns.setSpacing(24)
        columns.addLayout(left, 347)
        columns.addLayout(middle, 599)
        self.note = self.scans_tab = self.tabs = None
        if may("read notes"):  # doctors: one part at a time, in tabs
            self.build_tabs()
            self.parts = self.tabs
            middle.addWidget(self.tabs, 1)
            columns.addWidget(DepartmentPicture(own_department()), 390)
        else:                  # reception: everything side by side
            self.parts = self.details_area
            middle.addWidget(self.details_area, 1)
            self.right = QWidget()
            policy = self.right.sizePolicy()
            policy.setRetainSizeWhenHidden(True)  # the other columns stay where they are
            self.right.setSizePolicy(policy)
            right = QVBoxLayout(self.right)
            right.setContentsMargins(0, 0, 0, 0)
            right.setSpacing(12)
            right.addWidget(text_label("Appointments", "heading"))
            right.addWidget(self.appointments_area, 1)
            columns.addWidget(self.right, 374)
        middle.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addLayout(columns, 1)
        self.refresh()

    def build_tabs(self) -> None:
        # Doctors have no row of round buttons: the PDF is below the details.
        self.pdf_button = button("Save PDF", self.save_pdf, picture="download_pdf")
        self.details_area.widget().layout().insertWidget(
            1, self.pdf_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.notes_tab = self.build_notes_tab()
        tabs = [("Overview", self.details_area), ("Appointments", self.appointments_area),
                ("Clinical notes", self.notes_tab)]
        if may("read scans"):
            self.scans_tab, scans_layout = scrolling_tab()
            self.scans = QVBoxLayout()  # one card per scan
            self.scans.setSpacing(10)
            scans_layout.addLayout(self.scans)
            scans_layout.addStretch()
            tabs.append(("Scans", self.scans_tab))
        self.tabs = PillTabs("Patient details", tabs)

    def build_notes_tab(self) -> QWidget:
        """Create the tab for doctors: write a note, and read the earlier ones."""
        self.note = Field("New note", TextArea(), required=True)
        self.note_button = button("Save note", self.save_note, primary=True)
        self.note.control.textChanged.connect(lambda: self.note_button.setEnabled(
            bool(self.note.control.toPlainText().strip())))
        self.note_button.setEnabled(False)
        caution = text_label("A saved note cannot be changed or deleted.", "muted")
        caution.setWordWrap(False)
        above = QHBoxLayout()
        above.addWidget(self.note.label, 1)  # taken out of the field, to share one line
        above.addWidget(caution)
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(self.note, 1)
        row.addWidget(self.note_button, 0, Qt.AlignmentFlag.AlignBottom)
        area, notes_layout = scrolling_tab()  # only the saved notes scroll
        self.notes = QVBoxLayout()
        self.notes.setSpacing(12)
        notes_layout.addLayout(self.notes)
        notes_layout.addStretch()
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addLayout(above)
        layout.addLayout(row)
        layout.addWidget(area, 1)
        return page

    def refresh(self) -> None:
        """Fill the list again, and keep the selected patient if possible."""
        selected = self.patient["patient_id"] if self.patient else None
        everybody = search_patients()
        patients = search_patients(self.search.text())
        confusing = look_alikes(everybody)  # also when the search hides the other one

        self.list.blockSignals(True)  # do not react while the list is filled
        self.list.clear()
        for patient in patients:
            born = display_date(date.fromisoformat(patient["birth_date"]))
            item = self.list.add_person(
                patient["patient_id"], f"{patient['last_name']}, {patient['first_name']}",
                f"Born {born}", f"ID {patient['patient_id']}",
                "Similar name, check ID" if patient["patient_id"] in confusing else "")
            if patient["patient_id"] == selected:
                self.list.setCurrentItem(item)
        self.list.blockSignals(False)

        total = f"{len(everybody)} patient{'' if len(everybody) == 1 else 's'}"
        self.count.setText(f"{len(patients)} of {total}" if self.search.text().strip() else total)
        if self.search.text().strip():
            self.nobody_text.setText("No patient matches. Check the spelling or search by ID.")
        elif may("register patient"):
            self.nobody_text.setText("No patients yet. Register one, or add invented ones "
                                     "with: python -m meddesk.demo_data")
        else:
            self.nobody_text.setText("No patients yet. A patient appears here when they are "
                                     "registered with you, or have an appointment with you.")
        self.nobody.setVisible(not patients)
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
        for widget in (self.wristband, self.parts):
            widget.setVisible(shown)
        if may("edit patient"):
            self.actions.setVisible(shown)
        if self.tabs is None:
            self.right.setVisible(shown)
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
        """Show the facts about the patient, two in a row."""
        empty_layout(self.details)
        patient = self.patient
        address = ", ".join(part for part in (
            patient["address"], patient["postcode"], patient["city"]) if part)
        # A fixed space (U+00A0) keeps a phone number on one line.
        contact = ", ".join(part for part in (
            patient["contact_name"], patient["contact_relation"],
            (patient["contact_phone"] or "").replace(" ", "\u00a0")) if part)
        # An invisible space (U+200B) lets a long address continue on the next line.
        email = (patient["email"] or "").replace("@", "@\u200b")
        facts = [("person", "Gender", GENDERS[patient["gender"]]),
                 ("general_practice", "Doctor", patient["doctor_name"]),
                 ("phone", "Phone", patient["phone"]),
                 ("insurance", "Insurance", patient["insurance"]),
                 ("email", "Email", email), ("patients", "Contact", contact),
                 ("address", "Address", address),
                 ("blood_type", "Blood type", patient["blood_type"])]
        if may("use FHIR server"):
            server_id = link_for_patient(fhir_server(), patient["patient_id"])
            facts.append(("fhir_server", "FHIR server", f"Known with id {server_id}" if server_id
                          else "Not linked"))
        if may("use HL7"):
            sent = last_sent(patient["patient_id"])
            facts.append(("message", "Last HL7 message",
                          f"{display_time(sent['at'])}: {sent['status']}" if sent else "None sent"))
        for place, fact in enumerate(facts):
            self.details.addWidget(DetailTile(*fact), place // 2, place % 2)
        if patient["notes"]:  # free text, so it gets the whole width
            self.details.addWidget(DetailTile("document", "Notes from the reception",
                                              patient["notes"]), len(facts), 0, 1, 2)

    def show_appointments(self) -> None:
        """Show one card per appointment. Open ones have a Cancel button."""
        empty_layout(self.appointments)
        appointments = list_appointments(self.patient["patient_id"])
        if self.tabs is not None:
            self.tabs.set_text(self.appointments_area, f"Appointments ({len(appointments)})")
        in_a_row = 2 if self.tabs else 1  # doctors have a wider column
        for column in range(in_a_row):
            self.appointments.setColumnStretch(column, 1)
        for place, appointment in enumerate(appointments):
            cancel = None
            if appointment["status"] in OPEN_STATUSES and may("cancel appointment"):
                cancel = button("Cancel", lambda a=appointment: self.cancel(a))
                cancel.setProperty("role", "on-color")
                cancel.setAccessibleName(
                    f"Cancel appointment of {display_time(appointment['start_at'])}")
            self.appointments.addWidget(
                appointment_card(appointment, cancel, 23 if self.tabs else 25),
                place // in_a_row, place % in_a_row)
        if not appointments:
            frame, layout = card()
            layout.addWidget(text_label("No appointments yet."))
            self.appointments.addWidget(frame)

    def show_notes(self, new_patient: bool) -> None:
        """Show the notes of the patient, and the draft that belongs to them."""
        number = self.patient["patient_id"]
        if new_patient:
            self.note.clear_error()
            self.note.label.setText(f"New note for {patient_name(self.patient)}, ID {number}")
            self.note.control.setAccessibleName(self.note.label.text())
            self.note.control.setPlainText(self.drafts.pop(number, ""))
        empty_layout(self.notes)
        notes = list_notes(number)
        self.tabs.set_text(self.notes_tab, f"Clinical notes ({len(notes)})")
        for note in notes:
            self.notes.addWidget(note_card(note))
        if not notes:
            frame, layout = card()
            layout.addWidget(text_label("No notes yet. The first one you save appears here."))
            self.notes.addWidget(frame)

    def show_scans(self) -> None:
        """Show one card per scan, with a button to open it."""
        empty_layout(self.scans)
        scans = list_scans(self.patient["patient_id"])
        self.tabs.set_text(self.scans_tab, f"Scans ({len(scans)})")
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
            frame, layout = card()
            layout.addWidget(text_label("No scans yet."))
            self.scans.addWidget(frame)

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
                       keep="Keep writing"):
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
