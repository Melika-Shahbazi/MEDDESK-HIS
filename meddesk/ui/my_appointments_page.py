"""What a patient sees: only their own appointments, in larger text."""
from datetime import date, datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from meddesk.access import current_user
from meddesk.appointments import OPEN_STATUSES, STATUSES, list_appointments
from meddesk.clock import MONTH_NAMES, age_on, clinic_today, display_date, display_day
from meddesk.config import CLINIC_TIME_ZONE
from meddesk.patients import get_patient
from meddesk.ui.glass import GlassPanel
from meddesk.ui.icons import pixmap
from meddesk.ui.layouts import ShrinkingArea, scrolling_tab
from meddesk.ui.theme import colors
from meddesk.ui.widgets import AllergyBanner, FittedLabel, card, status, text_label

# How each appointment status looks
STATUS_KINDS = {"pending": "warning", "booked": "info", "fulfilled": "ok",
                "cancelled": "off", "noshow": "alert"}
# The departments in everyday words
PLAIN_WORDS = {"Cardiology": "heart", "Orthopedics": "bones and joints",
               "Neurology": "brain and nerves", "Pediatrics": "children"}


class Icon(QLabel):
    """A small icon in a color of the current mode."""

    def __init__(self, picture: str, color: str):
        super().__init__()
        self.picture, self.color = picture, color
        self.apply_colors()

    def apply_colors(self) -> None:
        self.setPixmap(pixmap(self.picture, colors[self.color], 22))


def sized(text: str, size: int, weight: int) -> QLabel:
    """Create a label with its own text size and weight."""
    label = text_label(text)
    label.setStyleSheet(f"font-size: {size}px; font-weight: {weight};")
    return label


def times(appointment: dict) -> tuple[datetime, int]:
    """Return the start of an appointment, and its length in minutes."""
    start, end = (datetime.fromisoformat(appointment[key]) for key in ("start_at", "end_at"))
    return start, int((end - start).total_seconds() // 60)


def next_card(appointment: dict | None) -> QFrame:
    """Create the large card with the next appointment."""
    frame = QFrame(objectName="next")
    frame.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(30, 22, 30, 26)
    layout.setSpacing(20)
    if appointment is None:
        layout.addWidget(sized("You have no appointments coming up.", 24, 600))
        return frame
    start, minutes = times(appointment)
    who = QVBoxLayout()
    who.setSpacing(0)
    who.addWidget(text_label("Your next appointment"))
    who.addWidget(sized(appointment["doctor_name"], 40, 600))
    department = appointment["department"]
    if department in PLAIN_WORDS:
        department += f" ({PLAIN_WORDS[department]})"
    who.addWidget(text_label(department, "muted"))
    who.addStretch()
    day = QVBoxLayout()
    day.setSpacing(0)
    number = sized(f"{start.day:02}", 96, 300)
    number.setFixedHeight(84)  # Qt keeps much empty space above and below large digits
    for label in (number, text_label(MONTH_NAMES[start.month - 1])):
        label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        label.setWordWrap(False)
        day.addWidget(label)
    top = QHBoxLayout()
    top.addLayout(who, 1)
    top.addLayout(day)

    bar = QFrame(objectName="bar")  # dark in both modes
    facts = QHBoxLayout(bar)
    facts.setContentsMargins(24, 10, 24, 10)
    facts.setSpacing(10)
    for picture, text in (("calendar", f"{display_day(start.date())} at {start:%H:%M}"),
                          ("clock", f"{minutes} minutes"),
                          ("general_practice", appointment["appointment_type"])):
        facts.addWidget(Icon(picture, "white"))
        label = text_label(text)
        label.setWordWrap(False)
        facts.addWidget(label)
        facts.addSpacing(16)
    facts.addStretch()
    layout.addLayout(top)
    layout.addWidget(bar)
    return frame


def small_card(appointment: dict) -> QFrame:
    """Create the card of one other appointment."""
    start, minutes = times(appointment)
    frame, layout = card()
    layout.setContentsMargins(26, 18, 26, 20)
    layout.setSpacing(4)
    layout.addWidget(sized(f"{display_day(start.date())} at {start:%H:%M}", 21, 600))
    layout.addWidget(text_label(
        f"{appointment['appointment_type']} with {appointment['doctor_name']}"))
    layout.addWidget(text_label(f"{appointment['department']}, {minutes} minutes", "muted"))
    layout.addSpacing(6)
    layout.addWidget(status(STATUS_KINDS[appointment["status"]],
                            STATUSES[appointment["status"]]))
    return frame


def section(heading: str, appointments: list[dict], empty: str) -> QVBoxLayout:
    """Create a column with a heading and its cards. Only the cards scroll."""
    area, rows = scrolling_tab()
    for appointment in appointments:
        rows.addWidget(small_card(appointment))
    if not appointments:
        frame, layout = card()
        layout.addWidget(text_label(empty))
        rows.addWidget(frame)
    rows.addStretch()
    column = QVBoxLayout()
    column.setSpacing(10)
    column.addWidget(sized(heading, 24, 500))
    column.addWidget(area, 1)
    return column


def details_panel(patient: dict) -> GlassPanel:
    """Create the panel that says who this is. It never scrolls."""
    panel = GlassPanel()
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(28, 24, 28, 26)
    layout.setSpacing(12)
    layout.addWidget(sized("Your details", 28, 500))
    born = date.fromisoformat(patient["birth_date"])
    for name, value in (
            ("Name", f"{patient['first_name']} {patient['last_name']}"),
            ("Born", f"{display_date(born)} ({age_on(born, clinic_today())} years)"),
            ("Patient ID", str(patient["patient_id"]))):
        fact = QVBoxLayout()
        fact.setSpacing(0)
        fact.addWidget(text_label(name, "muted"))
        shown = FittedLabel()  # always high enough for a long name
        shown.setText(value)
        shown.setStyleSheet(f"font-size: {24 if len(value) < 40 else 19}px; font-weight: 600;")
        fact.addWidget(shown)
        layout.addLayout(fact)
    allergies = AllergyBanner()
    layout.addWidget(allergies)
    allergies.show_patient(patient)

    help_card = QFrame(objectName="help")
    help_layout = QVBoxLayout(help_card)
    help_layout.setContentsMargins(24, 18, 24, 20)
    help_layout.setSpacing(6)
    title = QHBoxLayout()
    title.setSpacing(12)
    title.addWidget(Icon("phone", "ink"))
    title.addWidget(sized("Change or cancel", 20, 600), 1)
    help_layout.addLayout(title)
    help_layout.addWidget(text_label("To change or cancel an appointment, call the reception."))
    layout.addStretch()
    layout.addWidget(ShrinkingArea(help_card))
    return panel


class MyAppointmentsPage(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("large")  # larger text, see theme.py
        patient = get_patient(current_user()["patient_id"])

        now = datetime.now(CLINIC_TIME_ZONE)
        coming, earlier = [], []
        for appointment in list_appointments(patient["patient_id"]):
            is_coming = (appointment["status"] in OPEN_STATUSES
                         and datetime.fromisoformat(appointment["end_at"]) > now)
            (coming if is_coming else earlier).append(appointment)

        others = QHBoxLayout()
        others.setSpacing(20)
        others.addLayout(section("Also coming up", coming[1:], "Nothing else is planned."), 1)
        others.addLayout(section("Earlier or cancelled", earlier[::-1],  # newest first
                                 "Nothing yet."), 1)
        left = QVBoxLayout()
        left.setSpacing(14)
        left.addWidget(sized(f"Welcome, {patient['first_name']}", 44, 400))
        left.addWidget(next_card(coming[0] if coming else None))
        left.addLayout(others, 1)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(24)
        layout.addLayout(left, 840)
        layout.addWidget(details_panel(patient), 480)
