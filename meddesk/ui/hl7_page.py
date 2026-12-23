"""Reception: the inbox for HL7 messages, and the receiver that fills it."""
from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QHBoxLayout, QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget)

from meddesk.clock import display_date, display_time
from meddesk.config import hl7_destination, hl7_port
from meddesk.hl7_inbox import accept, describe_birth, list_messages, receive, reject, review
from meddesk.hl7_messages import name_in_text
from meddesk.hl7_network import Receiver
from meddesk.ui.edit_dialog import describe_value
from meddesk.ui.form import Choice, Field
from meddesk.ui.widgets import (Message, PersonList, Wristband, button, card, confirm, status,
                                text_label)

FIELD_NAMES = {
    "first_name": "First name", "last_name": "Last name", "birth_date": "Birth date",
    "gender": "Gender", "phone": "Phone", "email": "Email", "address": "Address",
    "city": "City", "postcode": "Postcode", "contact_name": "Emergency contact",
    "contact_relation": "Relationship", "contact_phone": "Phone of the contact",
}
# status of a message -> (look, words)
STATUSES = {
    "waiting": ("warning", "Waiting for a decision"), "accepted": ("ok", "Accepted"),
    "rejected": ("info", "Rejected"), "sending": ("warning", "Not finished"),
    "sent": ("ok", "Accepted by the receiver"), "refused": ("alert", "Not accepted"),
    "no answer": ("warning", "No usable reply. It may have arrived."),
}


class Hl7Page(QWidget):
    opened = Signal(int, str)  # patient number and message, after a message was accepted
    arrived = Signal()         # sent by the network thread, delivered in the main thread

    def __init__(self):
        super().__init__()
        self.receiver = None
        self.review = None  # what the message on the screen would do

        self.receiver_status = Message()
        self.receiver_button = button("Start receiver", self.switch_receiver)
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(self.receiver_status, 1)
        top.addWidget(self.receiver_button)

        self.filter = Field("Show", Choice([("Waiting", "waiting"), ("All received", "in"),
                                            ("Sent", "out")]), required=True)
        self.filter.control.currentIndexChanged.connect(lambda _index: self.refresh())
        self.count = text_label(role="muted")
        self.list = PersonList("HL7 messages")
        self.list.itemSelectionChanged.connect(self.show_selected)
        left = QVBoxLayout()
        left.setSpacing(8)
        left.addWidget(self.filter)
        left.addWidget(self.count)
        left.addWidget(self.list, 1)

        self.message = Message()
        self.wristband = Wristband()
        self.empty = text_label("Select a message in the list.", "muted")
        self.details = QScrollArea()
        self.details.setWidgetResizable(True)
        self.accept_button = button("Accept", self.accept_selected, primary=True)
        self.reject_button = button("Reject", self.reject_selected, danger=True)
        self.decision = QWidget()
        buttons = QHBoxLayout(self.decision)
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.addWidget(self.accept_button)
        buttons.addWidget(self.reject_button)
        buttons.addStretch()
        right = QVBoxLayout()
        right.setSpacing(12)
        for widget in (self.message, self.wristband, self.empty):
            right.addWidget(widget)
        right.addWidget(self.details, 1)
        right.addWidget(self.decision)
        right.addStretch()

        columns = QHBoxLayout()
        columns.setSpacing(28)
        columns.addLayout(left, 2)
        columns.addLayout(right, 4)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addWidget(text_label("HL7 messages", "title"))
        layout.addLayout(top)
        layout.addLayout(columns, 1)
        self.arrived.connect(self.refresh)
        self.show_receiver()
        self.refresh()

    # ---- The receiver ----

    def switch_receiver(self) -> None:
        """Start the receiver, or stop it."""
        self.message.clear_text()
        if self.receiver is not None:
            self.stop_receiver()
            return
        try:
            self.receiver = Receiver(hl7_port(), self.answer)
        except OSError:
            self.message.show_text("alert", f"Port {hl7_port()} is already in use. Close the "
                                   "other program, or set MEDDESK_HL7_PORT to another number.")
            return
        self.receiver.start()
        self.show_receiver()

    def answer(self, raw: bytes) -> str:
        """Runs in the network thread, so it must not touch the window."""
        reply = receive(raw)
        self.arrived.emit()
        return reply

    def stop_receiver(self) -> None:
        if self.receiver is not None:
            self.receiver.stop()
            self.receiver = None
        self.show_receiver()

    def show_receiver(self) -> None:
        running = self.receiver is not None
        host, port = hl7_destination()
        text = (f"Receiving on this computer, port {hl7_port()}. It stops when you log out."
                if running else "The receiver is stopped. Other systems cannot send messages.")
        self.receiver_status.show_text("ok" if running else "info",
                                       f"{text} Messages are sent to {host}:{port}.")
        self.receiver_button.setText("Stop receiver" if running else "Start receiver")

    # ---- The list ----

    def showEvent(self, event) -> None:  # Qt calls this when the page opens
        self.refresh()
        super().showEvent(event)

    def refresh(self) -> None:
        """Read the messages again, and keep the same one selected."""
        selected, shown = self.list.selected_value(), self.filter.control.currentData()
        self.list.blockSignals(True)
        self.list.clear()
        messages = list_messages("out" if shown == "out" else "in", shown == "waiting")
        self.rows = {row["message_id"]: row for row in messages}
        for row in messages:
            at = datetime.fromisoformat(row["at"])
            item = self.list.add_person(row["message_id"], name_in_text(row["text"]),
                                        f"{display_date(at.date())}, {at:%H:%M}, {row['peer']}",
                                        row["event"].replace("^", " "))
            item.setSelected(row["message_id"] == selected)
        self.list.blockSignals(False)
        self.count.setText("No messages." if not messages else
                           f"{len(messages)} message{'s' if len(messages) > 1 else ''}, newest first")
        if self.list.selected_value() is None or selected is None:
            self.show_selected()

    # ---- One message ----

    def show_selected(self) -> None:
        """Show the highlighted message in words, and as it was received."""
        row = self.rows.get(self.list.selected_value())
        self.review = None
        self.wristband.hide()
        self.decision.hide()
        self.details.setVisible(row is not None)
        self.empty.setVisible(row is None)
        if row is None:
            return
        self.message.clear_text()
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 12, 0)
        layout.setSpacing(12)
        layout.addWidget(status(*STATUSES[row["status"]]))
        if row["status"] == "waiting":
            self.show_review(layout, row["message_id"])
        frame, box = card()
        box.addWidget(text_label("The message as text", "heading"))
        text = QPlainTextEdit(row["text"].replace("\r", "\n").strip())
        text.setReadOnly(True)
        text.setTabChangesFocus(True)
        text.setAccessibleName("The message as text")
        text.setMinimumHeight(190)
        box.addWidget(text)
        layout.addWidget(frame)
        layout.addStretch()
        self.details.setWidget(content)  # Qt deletes the content of before

    def show_review(self, layout: QVBoxLayout, message_id: int) -> None:
        """Show what a waiting message would do, and the two decisions."""
        try:
            self.review = review(message_id)
        except ValueError as error:
            layout.addWidget(status("alert", str(error)))
            return
        seen, message = self.review, self.review["message"]
        if seen["patient"]:
            self.wristband.show_patient(seen["patient"])
            self.wristband.show()
        for text in ([seen["problem"]] if seen["problem"] else []) + seen["warnings"]:
            warning = Message()  # not status(): this one continues on the next line
            layout.addWidget(warning)
            warning.show_text("alert" if text == seen["problem"] else "warning", text)

        frame, box = card()
        if seen["kind"] == "appointment":
            visit = message["appointment"]
            heading = "New appointment"
            facts = [("When", display_time(visit["start"].isoformat()) if visit["start"] else None),
                     ("With", visit["doctor"]), ("Reason", visit["reason"])]
            action = "Mark as handled"
        elif seen["kind"] == "new":
            heading = f"New patient: {name_in_text(seen['text'])}"
            facts = [(FIELD_NAMES[field], self.words(field, value))
                     for field, value in message["data"].items()]
            action = "Register this patient"
        else:
            heading = "Changes" if seen["changes"] else "Nothing changes"
            facts = [(FIELD_NAMES[field],
                      f"{describe_value(field, before)}  →  {describe_value(field, after)}")
                     for field, (before, after) in seen["changes"].items()]
            action = "Accept the changes" if seen["changes"] else "Mark as handled"
        box.addWidget(text_label(heading, "heading"))
        facts.append(("Patient ID in the message", f"{message['source_id']} ({message['source']})"))
        for label, value in facts:
            pair = QVBoxLayout()
            pair.setSpacing(0)
            pair.addWidget(text_label(label, "muted"))
            pair.addWidget(text_label(value or "Not in the message"))
            box.addLayout(pair)
        if seen["kind"] == "appointment":
            box.addWidget(text_label("MedDesk does not book it by itself. Book it on the page "
                                     "Patients, then mark this message as handled."))
        layout.addWidget(frame)
        self.accept_button.setText(action)
        self.accept_button.setVisible(not seen["problem"])
        self.decision.show()

    def words(self, field: str, value) -> str:
        if field == "birth_date":  # a date here, but text in the database
            return display_date(value) if value else "nothing"
        return describe_value(field, value)

    def person(self) -> str:
        """Return who the message is about, for a confirmation."""
        patient, message = self.review["patient"], self.review["message"]
        if patient:
            born = display_date(datetime.fromisoformat(patient["birth_date"]).date())
            return (f"{patient['first_name']} {patient['last_name']}, born {born}, "
                    f"ID {patient['patient_id']}")
        born = describe_birth(message)
        return f"{name_in_text(self.review['text'])}, {born[0].lower()}{born[1:]}"

    def accept_selected(self) -> None:
        seen, person = self.review, self.person()
        question = {"new": "Register {}?", "update": "Change the record of {}?",
                    "appointment": "Mark the message about {} as handled?"}[seen["kind"]]
        if seen["kind"] == "update" and not seen["changes"]:
            question = "Mark the message about {} as handled?"
        text = "\n\n".join([question.format(person), *seen["warnings"]])
        if not confirm(self, "Accept message", text, self.accept_button.text()):
            return
        try:
            number = accept(seen["message_id"], seen)
        except ValueError as error:
            self.refresh()
            self.show_selected()
            self.message.show_text("alert", f"Nothing was saved. {error}")
            return
        self.refresh()
        if seen["kind"] == "new":
            self.opened.emit(number, f"{person} was registered. Allergies are not recorded: "
                             "ask the patient.")
        elif seen["changes"]:
            self.opened.emit(number, f"The changes to {person} were saved.")
        else:
            self.message.show_text("ok", f"Handled: the message about {person}.")

    def reject_selected(self) -> None:
        person = self.person()
        if not confirm(self, "Reject message", f"Reject the message about {person}?\n\n"
                       "Nothing changes in MedDesk. The sender is not told.", "Reject message"):
            return
        try:
            reject(self.review["message_id"])
        except ValueError as error:
            self.message.show_text("alert", str(error))
            return
        self.refresh()
        self.message.show_text("ok", f"Rejected: the message about {person}.")
