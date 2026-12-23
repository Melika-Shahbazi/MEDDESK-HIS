"""What a patient sees: only their own appointments, in larger text."""
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from meddesk.access import current_user
from meddesk.appointments import OPEN_STATUSES, STATUSES, list_appointments
from meddesk.clock import display_day
from meddesk.config import CLINIC_TIME_ZONE
from meddesk.patients import get_patient
from meddesk.ui.layouts import scrolling_tab
from meddesk.ui.patients_page import STATUS_KINDS
from meddesk.ui.widgets import Wristband, card, status, text_label


class MyAppointmentsPage(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("large")
        self.setStyleSheet('#large QLabel { font-size: 18px; }'
                           ' #large QLabel[role="title"] { font-size: 30px; }'
                           ' #large QLabel[role="heading"] { font-size: 21px; }')
        number = current_user()["patient_id"]
        wristband = Wristband()
        wristband.show_patient(get_patient(number))
        area, self.rows = scrolling_tab()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(text_label("My appointments", "title"))
        layout.addWidget(text_label("To change or cancel an appointment, call the reception.",
                                    "muted"))
        layout.addWidget(wristband)
        layout.addWidget(area, 1)

        now = datetime.now(CLINIC_TIME_ZONE)
        coming, earlier = [], []
        for appointment in list_appointments(number):
            is_coming = (appointment["status"] in OPEN_STATUSES
                         and datetime.fromisoformat(appointment["end_at"]) > now)
            (coming if is_coming else earlier).append(appointment)
        self.add_section("Coming up", coming, "You have no appointments coming up.")
        if earlier:
            self.add_section("Earlier or cancelled", earlier[::-1])  # newest first
        self.rows.addStretch()

    def add_section(self, heading: str, appointments: list[dict], empty: str = "") -> None:
        self.rows.addWidget(text_label(heading, "heading"))
        for appointment in appointments:
            start, end = (datetime.fromisoformat(appointment[key]) for key in ("start_at", "end_at"))
            minutes = int((end - start).total_seconds() // 60)
            frame, layout = card()
            text = QVBoxLayout()
            text.setSpacing(2)
            text.addWidget(text_label(f"{display_day(start.date())} at {start:%H:%M}", "heading"))
            text.addWidget(text_label(
                f"{appointment['appointment_type']} with {appointment['doctor_name']}"))
            text.addWidget(text_label(f"{appointment['department']}, {minutes} minutes", "muted"))
            row = QHBoxLayout()
            row.addLayout(text, 1)
            row.addWidget(status(STATUS_KINDS[appointment["status"]],
                                 STATUSES[appointment["status"]]), 0,
                          Qt.AlignmentFlag.AlignVCenter)
            layout.addLayout(row)
            self.rows.addWidget(frame)
        if not appointments:
            self.rows.addWidget(text_label(empty))
