"""Admin: who did what, and when."""
from datetime import datetime

from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QTableWidgetItem, QVBoxLayout, QWidget

from meddesk.access import audit_entries
from meddesk.clock import display_date
from meddesk.ui.form import Choice, Field
from meddesk.ui.users_page import data_table
from meddesk.ui.widgets import button, text_label
from meddesk.users import list_users

LIMIT = 500  # lines on the screen


class AuditPage(QWidget):
    def __init__(self):
        super().__init__()
        users = [(user["full_name"], user["user_id"]) for user in list_users()]
        self.user = Field("User", Choice(users, first="All users"), required=True)
        self.patient = Field("Patient ID", QLineEdit())
        self.user.control.currentIndexChanged.connect(lambda _index: self.refresh())
        self.patient.control.textChanged.connect(lambda _text: self.refresh())
        filters = QHBoxLayout()
        filters.setSpacing(16)
        filters.addWidget(self.user, 2)
        filters.addWidget(self.patient, 1)
        filters.addStretch(2)
        self.count = text_label(role="muted")
        self.table = data_table("Audit log", ["Date and time", "User", "Action", "Patient ID",
                                              "Detail"], stretch=[1, 2, 4])
        self.table.verticalHeader().setDefaultSectionSize(46)

        top = QHBoxLayout()
        top.addWidget(text_label("Audit log", "title"), 1)
        top.addWidget(button("Refresh", self.refresh))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addWidget(text_label("Who did what, and when. Nobody can change or delete a line "
                                    "in this application.", "muted"))
        layout.addLayout(filters)
        layout.addWidget(self.count)
        layout.addWidget(self.table, 1)
        self.refresh()

    def showEvent(self, event) -> None:  # Qt calls this when the page opens
        self.refresh()
        super().showEvent(event)

    def refresh(self) -> None:
        number = self.patient.control.text().strip()
        if number and not (number.isdecimal() and len(number) < 10):
            self.table.setRowCount(0)
            self.count.setText("The patient ID is a whole number, such as 12.")
            return
        entries = audit_entries(int(number) if number else None,
                                self.user.control.currentData(), LIMIT)
        self.table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            at = datetime.fromisoformat(entry["at"])
            values = (f"{display_date(at.date())}, {at:%H:%M:%S}", entry["name"], entry["action"],
                      str(entry["patient_id"] or ""), entry["detail"] or "")
            for column, text in enumerate(values):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                self.table.setItem(row, column, item)
        self.count.setText("Nothing matches." if not entries
                           else f"The newest {LIMIT} lines." if len(entries) == LIMIT
                           else f"{len(entries)} line{'s' if len(entries) > 1 else ''}, newest first.")
