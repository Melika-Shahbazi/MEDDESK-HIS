"""The page to book an appointment for one patient."""
from datetime import date, datetime, time, timedelta

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)

from meddesk.appointments import (APPOINTMENT_TYPES, PRIORITIES, DoubleBooking, add_appointment,
                                  busy_periods)
from meddesk.clock import (DAYS, MONTH_NAMES, clinic_period, clinic_today, display_day, parse_date,
                           short_day)
from meddesk.config import CLINIC_TIME_ZONE
from meddesk.doctors import list_doctors
from meddesk.ui.cards import CutCard
from meddesk.ui.form import Field, TextArea
from meddesk.ui.icons import circle
from meddesk.ui.layouts import ShrinkingArea, empty_layout, scrolling_tab
from meddesk.ui.theme import DARK_TEXT, DEPARTMENTS, OTHER_DEPARTMENT, colors
from meddesk.ui.widgets import (Message, PillChoice, TwoWeights, Wristband, button, round_button,
                                text_label)

# Every quarter of an hour, from 08:00 to 17:45
START_TIMES = [time(hour, minute) for hour in range(8, 18) for minute in (0, 15, 30, 45)]
IN_A_ROW = 8  # two hours


class LabelButton(QPushButton):
    """A button with lines of text in different sizes. It can be chosen."""

    def __init__(self, role: str, chosen_color: str):
        """chosen_color is the color of the text while the button is chosen."""
        super().__init__()
        self.setProperty("role", role)
        self.setCheckable(True)
        self.chosen_color = chosen_color
        self.lines = []  # (label, style)
        self.column = QVBoxLayout(self)
        self.column.setSpacing(0)
        self.toggled.connect(lambda _checked: self.apply_colors())

    def add_line(self, text: str, style: str) -> None:
        label = text_label(text)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.lines.append((label, style))
        self.column.addWidget(label)
        self.apply_colors()

    def apply_colors(self) -> None:
        name = ("muted" if not self.isEnabled() else
                self.chosen_color if self.isChecked() else "ink")
        for label, style in self.lines:
            label.setStyleSheet(f"color: {colors[name]}; {style}")


class DoctorButton(LabelButton):
    """One doctor, with the icon and the color of the department."""

    def __init__(self, doctor: dict):
        super().__init__("option", "bg")
        self.doctor = doctor
        color, picture = DEPARTMENTS.get(doctor["department"], OTHER_DEPARTMENT)
        image = QLabel()
        image.setPixmap(circle(picture, DARK_TEXT, color, 48, 22))
        image.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.column.setContentsMargins(14, 12, 10, 12)
        self.column.addWidget(image)
        self.column.addStretch()
        self.add_line(doctor["name"], "font-size: 16px; font-weight: 600;")
        self.add_line(doctor["department"], "font-size: 15px;")
        self.setAccessibleName(f"{doctor['name']}, {doctor['department']}")


class BookingPage(QWidget):
    """Books for the patient on its wristband. That patient cannot change."""
    closed = Signal()
    booked = Signal(int, str)  # patient number, message

    def __init__(self, patient: dict):
        super().__init__()
        self.patient = patient
        self.name = f"{patient['first_name']} {patient['last_name']}"
        self.day = None    # the chosen day
        self.start = None  # the chosen time
        self.first_day = clinic_today() - timedelta(days=clinic_today().weekday())  # a Monday

        heading = TwoWeights(38, 300, 700)
        heading.setWordWrap(False)
        heading.show_parts("Book an", "Appointment")
        top = QHBoxLayout()
        top.addWidget(heading)
        top.addStretch()
        back = self.name if len(self.name) < 30 else "the patient"
        top.addWidget(button(f"Back to {back}", self.closed.emit, picture="chevron_left"))

        # Left: the choices, which scroll
        self.area, left = scrolling_tab()
        self.area.setMinimumWidth(770)  # room for the types of appointment in one row
        left.addWidget(text_label("Which doctor?", "heading"))
        left.addLayout(self.build_doctors())
        left.addLayout(self.build_kinds())
        left.addLayout(self.build_week())
        self.date_error = Message()
        left.addWidget(self.date_error)
        self.slots_ = QGridLayout()  # the start times
        self.slots_.setSpacing(6)
        for column in range(IN_A_ROW):
            self.slots_.setColumnStretch(column, 1)
        left.addLayout(self.slots_)
        left.addLayout(self.build_details())
        left.addStretch()

        # Right: who, what and when. The wristband never scrolls.
        wristband = Wristband()
        wristband.show_patient(patient)
        self.message = Message()
        self.book_button = button(f"Book for {back}", self.save, primary=True)
        self.book_button.setProperty("large", True)
        self.missing = text_label(role="muted")
        self.missing.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.summary_area = ShrinkingArea(self.build_summary())
        right = QVBoxLayout()
        right.setSpacing(14)
        for widget in (wristband, self.summary_area, self.message, self.book_button, self.missing):
            right.addWidget(widget)
        right.addStretch()

        columns = QHBoxLayout()
        columns.setSpacing(24)
        columns.addWidget(self.area, 834)
        columns.addLayout(right, 510)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addLayout(columns, 1)
        self.show_week()
        self.show_times()

    # ---- the parts of the page ----

    def build_doctors(self) -> QGridLayout:
        """One button per doctor. The patient's own doctor is chosen already."""
        doctors = list_doctors()
        in_a_row = 3 if len(doctors) <= 3 else 5
        self.doctor_group = QButtonGroup(self)
        grid = QGridLayout()
        grid.setSpacing(10)
        for place, doctor in enumerate(doctors):
            item = DoctorButton(doctor)
            item.setChecked(doctor["doctor_id"] == self.patient["doctor_id"])
            item.clicked.connect(self.show_times)
            self.doctor_group.addButton(item)
            grid.addWidget(item, place // in_a_row, place % in_a_row)
        return grid

    def build_kinds(self) -> QGridLayout:
        """What the appointment is for, and how long it takes."""
        self.kind = PillChoice({kind: kind for kind in APPOINTMENT_TYPES}, None, "What for?")
        self.minutes = PillChoice({m: str(m) for m in (15, 30, 45, 60)}, 30, "Minutes")
        self.kind.changed.connect(self.show_summary)
        self.minutes.changed.connect(self.show_times)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(6)
        grid.addWidget(text_label("What for?", "heading"), 0, 0)
        grid.addWidget(text_label("Minutes", "heading"), 0, 1)
        for column, pills in enumerate((self.kind, self.minutes)):
            pills.setProperty("narrow", True)
            grid.addWidget(pills, 1, column)
        grid.setColumnStretch(2, 1)
        return grid

    def build_week(self) -> QVBoxLayout:
        """The seven days of one week, with arrows and a field for a far date."""
        self.month = TwoWeights(24, 600, 400)
        self.month.setWordWrap(False)
        self.date = QLineEdit()
        self.date.setFixedWidth(150)
        self.date.setPlaceholderText("11 01 2027")
        self.date.textChanged.connect(self.go_to_date)
        label = text_label("&Go to date", "label")
        label.setTextFormat(Qt.TextFormat.AutoText)  # shows & as a shortcut
        label.setWordWrap(False)
        label.setBuddy(self.date)
        self.before = round_button("Week before", "chevron_left", lambda: self.move_week(-7))
        after = round_button("Next week", "chevron_right", lambda: self.move_week(7))
        row = QHBoxLayout()
        row.addWidget(self.month)
        row.addStretch()
        for widget in (label, self.date, self.before, after):
            row.addWidget(widget)

        strip = QFrame()
        strip.setProperty("role", "week")
        self.day_group = QButtonGroup(self)
        self.day_buttons = []
        days = QHBoxLayout(strip)
        days.setContentsMargins(5, 5, 5, 5)
        days.setSpacing(4)
        for weekday, name in enumerate(DAYS):
            item = LabelButton("day", "ink")
            item.column.setContentsMargins(4, 8, 4, 8)
            item.add_line(name[:3], "font-size: 16px;")
            item.add_line("", "font-size: 23px; font-weight: 600;")
            for line, _style in item.lines:
                line.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            item.clicked.connect(
                lambda _checked, n=weekday: self.choose_day(self.first_day + timedelta(days=n)))
            self.day_group.addButton(item)
            self.day_buttons.append(item)
            days.addWidget(item, 1)
        column = QVBoxLayout()
        column.setSpacing(8)
        column.addLayout(row)
        column.addWidget(strip)
        return column

    def build_details(self) -> QVBoxLayout:
        self.priority = PillChoice(PRIORITIES, "routine", "Priority")
        self.reason = Field("Reason", TextArea())
        self.notes = Field("Notes", TextArea())
        column = QVBoxLayout()
        column.setSpacing(12)
        column.addWidget(text_label("Priority", "heading"))
        column.addWidget(self.priority)
        texts = QHBoxLayout()
        texts.setSpacing(20)
        texts.addWidget(self.reason)
        texts.addWidget(self.notes)
        column.addLayout(texts)
        return column

    def build_summary(self) -> CutCard:
        self.summary = CutCard(OTHER_DEPARTMENT[0], "calendar")
        self.summary.setMinimumHeight(196)
        self.lines = [text_label() for _line in range(5)]
        layout = QVBoxLayout(self.summary)
        layout.setContentsMargins(26, 20, 26, 22)
        layout.setSpacing(0)
        for position, (label, style) in enumerate(zip(self.lines, (
                "font-size: 19px; font-weight: 600;", "font-size: 17px;",
                "font-size: 32px;", "font-size: 32px; font-weight: 700;", "font-size: 17px;"))):
            label.setStyleSheet(f"color: {DARK_TEXT}; {style}")
            if position == 2:
                layout.addSpacing(16)
                layout.addStretch()
            if position > 2:
                label.setContentsMargins(0, 0, CutCard.CUT, 0)  # stay out of the corner
            layout.addWidget(label)
        return self.summary

    # ---- what the user does ----

    def doctor(self) -> dict | None:
        chosen = self.doctor_group.checkedButton()
        return chosen.doctor if chosen else None

    def choose_day(self, day: date) -> None:
        """Show the week of this day, and the times on it."""
        self.day = day
        self.date_error.clear_text()
        self.first_day = day - timedelta(days=day.weekday())
        self.show_week()
        self.show_times()
        if self.doctor() is not None:  # show all the times, once Qt has placed them
            last = self.time_group.buttons()[-1]
            QTimer.singleShot(0, last, lambda: self.area.ensureWidgetVisible(last, 0, 10))

    def move_week(self, days: int) -> None:
        self.day = None
        self.first_day += timedelta(days=days)
        self.show_week()
        self.show_times()

    def go_to_date(self, text: str) -> None:
        """Open a typed date. While it is not complete, nothing happens."""
        self.date_error.clear_text()
        day = parse_date(text)
        if day is None:
            return
        if day < clinic_today():
            self.date_error.show_text(
                "field", "This date is in the past. Enter today or a later date.")
        elif day.year > clinic_today().year + 5:
            self.date_error.show_text("field", "This date is far away. Check the year.")
        else:
            self.choose_day(day)

    def show_week(self) -> None:
        last_day = self.first_day + timedelta(days=6)
        months = [MONTH_NAMES[self.first_day.month - 1]]
        if last_day.month != self.first_day.month:  # a week can be in two months
            months.append(MONTH_NAMES[last_day.month - 1])
        self.month.show_parts("When?", f"{' and '.join(months)} {last_day.year}")
        today = clinic_today()
        self.before.setEnabled(self.first_day > today)
        self.day_group.setExclusive(False)  # so that no day can be chosen
        for number, item in enumerate(self.day_buttons):
            day = self.first_day + timedelta(days=number)
            item.lines[1][0].setText(f"{day.day:02}")
            item.setAccessibleName(display_day(day))
            item.setEnabled(day >= today)
            item.setChecked(day == self.day)
            item.apply_colors()
        self.day_group.setExclusive(True)

    def show_times(self) -> None:
        """Show the start times. One that is not possible says why."""
        self.start = None  # another doctor, day or length: choose the time again
        empty_layout(self.slots_)
        self.time_group = QButtonGroup(self)
        if self.doctor() is None or self.day is None:
            self.slots_.addWidget(text_label("Choose a doctor and a day to see the times.",
                                             "muted"), 0, 0, 1, IN_A_ROW)
            self.show_summary()
            return
        busy = busy_periods(self.doctor()["doctor_id"], self.day)
        now = datetime.now(CLINIC_TIME_ZONE)
        for place, at in enumerate(START_TIMES):
            begin, end = map(datetime.fromisoformat,
                             clinic_period(self.day, at, self.minutes.value()))
            problem = ("over" if begin <= now else
                       "taken" if any(begin < busy_to and end > busy_from
                                      for busy_from, busy_to in busy) else "")
            item = QPushButton(f"{at:%H:%M} {problem}".strip())
            item.setProperty("role", "slot")
            item.setCheckable(True)
            item.setEnabled(not problem)
            item.clicked.connect(lambda _checked, at=at: self.choose_time(at))
            self.time_group.addButton(item)
            self.slots_.addWidget(item, place // IN_A_ROW, place % IN_A_ROW)
        self.show_summary()

    def choose_time(self, at: time) -> None:
        self.start = at
        self.show_summary()

    def show_summary(self) -> None:
        """Repeat what is chosen. Say what is still missing."""
        self.message.clear_text()
        doctor = self.doctor()
        texts = (doctor["name"] if doctor else "Choose a doctor",
                 doctor["department"] if doctor else "",
                 short_day(self.day) if self.day else "Choose a day",
                 f"at {self.start:%H:%M}" if self.start else "Choose a time",
                 f"{self.kind.value() or 'Choose what for'}, {self.minutes.value()} minutes")
        for label, text in zip(self.lines, texts):
            label.setText(text)
        self.summary.color = DEPARTMENTS.get(doctor["department"] if doctor else "",
                                             OTHER_DEPARTMENT)[0]
        self.summary.update()
        missing = [text for ready, text in (
            (doctor, "Choose a doctor."), (self.kind.value(), "Choose what it is for."),
            (self.day, "Choose a day."), (self.start is not None, "Choose a time.")) if not ready]
        self.missing.setText(missing[0] if missing else "")
        self.book_button.setEnabled(not missing)

    def save(self) -> None:
        """Book it. The database checks again that the doctor is free."""
        try:
            add_appointment(self.patient["patient_id"], self.doctor()["doctor_id"], self.day,
                            self.start, self.minutes.value(), self.kind.value(),
                            priority=self.priority.value(),
                            reason=self.reason.control.toPlainText(),
                            notes=self.notes.control.toPlainText())
        except DoubleBooking as error:  # somebody booked it a moment ago
            self.show_times()
            self.message.show_text("alert", f"Not booked. {error}")
            return
        except ValueError as error:
            self.message.show_text("alert", f"Not booked. {error}")
            return
        self.reason.control.clear()  # saved, so nothing is lost when the page closes
        self.notes.control.clear()
        self.booked.emit(self.patient["patient_id"],
                         f"Booked for {self.name}: {display_day(self.day)} at {self.start:%H:%M}.")

    def unsaved(self) -> bool:
        """Return True if a reason or a note was typed."""
        return any(field.control.toPlainText().strip() for field in (self.reason, self.notes))
