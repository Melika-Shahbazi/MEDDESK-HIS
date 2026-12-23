"""Small building blocks that every page uses."""
from datetime import date
from html import escape

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QButtonGroup, QDialog, QFrame, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QPushButton, QSizePolicy, QStackedWidget, QStyle,
                               QStyledItemDelegate, QVBoxLayout, QWidget)

from meddesk.clock import age_on, clinic_today, display_date
from meddesk.patients import allergy_summary
from meddesk.ui.icons import draw_icon, pixmap
from meddesk.ui.theme import MESSAGES, TAGS, colors


def text_label(text: str = "", role: str = "") -> QLabel:
    """Create a label that shows text exactly as it is.

    Qt would otherwise read a name such as "<b>Ann</b>" as formatting. Names
    from a server could use that to change what the screen shows.
    """
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setProperty("role", role)  # the style sheet uses it
    return label


class FittedLabel(QLabel):
    """A label that is always high enough for its text.

    In a small window Qt would otherwise cut the last lines. That must never
    happen to a name or a list of allergies.
    """

    def __init__(self):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.lowest = 0  # height for a text of one line

    def fit(self) -> None:
        self.setMinimumHeight(max(self.lowest, self.heightForWidth(self.width())))

    def resizeEvent(self, event) -> None:  # Qt calls this when the width changes
        super().resizeEvent(event)
        self.fit()


class TwoWeights(FittedLabel):
    """One line in two weights, such as a light first name and a bold last name."""

    def __init__(self, size: int, first_weight: int = 400, second_weight: int = 700):
        super().__init__()
        self.weights = first_weight, second_weight
        self.size = size
        self.tight = -size / 40 if size > 30 else 0  # large text looks better closer together
        self.plain = ""
        self.setTextFormat(Qt.TextFormat.RichText)

    def show_parts(self, first: str, second: str, space: str = " ") -> None:
        self.plain = f"{first}{space}{second}"
        # A very long name gets smaller, so that it leaves room for the allergies.
        self.setStyleSheet(f"font-size: {self.size if len(self.plain) < 30 else min(self.size, 24)}px;")
        # escape(): a name such as "<b>Ann</b>" must stay text, never formatting
        self.setText(space.join(
            f'<span style="font-weight: {weight}; letter-spacing: {self.tight}px">{escape(text)}</span>'
            for text, weight in zip((first, second), self.weights)))
        self.setAccessibleName(self.plain)
        self.fit()


def logo() -> QHBoxLayout:
    """Create the sign of MedDesk with its name."""
    sign = QLabel()
    sign.setPixmap(pixmap("logo", "", 44))
    name = TwoWeights(23, 700, 400)
    name.setWordWrap(False)
    name.show_parts("Med", "Desk", space="")
    layout = QHBoxLayout()
    layout.setSpacing(12)
    layout.addWidget(sign)
    layout.addWidget(name)
    return layout


class Button(QPushButton):
    """A button that can have an icon in the colors of the current mode."""

    def __init__(self, text: str, picture: str = "", color: str = "ink"):
        """color is a name in theme.colors."""
        super().__init__(text)
        self.picture, self.color = picture, color
        self.setAutoDefault(True)  # the Enter key works when it has the focus
        self.apply_colors()

    def apply_colors(self) -> None:
        if not self.picture:
            return
        space = 6 if self.text() else 0  # Qt puts the text too close to the icon
        icon = QIcon(pixmap(self.picture, colors[self.color], space=space))
        icon.addPixmap(pixmap(self.picture, colors["muted"], space=space), QIcon.Mode.Disabled)
        self.setIcon(icon)
        self.setIconSize(QSize(20 + space, 20))


def button(text: str, action, primary: bool = False, picture: str = "",
           danger: bool = False) -> Button:
    """Create a button that calls action when it is pressed."""
    widget = Button(text, picture, "white" if primary else "ink")
    widget.setProperty("role", "primary" if primary else "danger" if danger else "")
    widget.clicked.connect(lambda: action())
    return widget


def round_button(name: str, picture: str, action) -> Button:
    """Create a round button with only an icon. name is its tooltip."""
    widget = Button("", picture)
    widget.setProperty("role", "round")
    widget.setAccessibleName(name)
    widget.setToolTip(name)
    widget.clicked.connect(lambda: action())
    return widget


def card() -> tuple[QFrame, QVBoxLayout]:
    """Create a colored panel. Return it with the layout to fill."""
    frame = QFrame()
    frame.setProperty("role", "card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(22, 16, 22, 18)
    layout.setSpacing(10)
    frame.setMinimumHeight(60)  # lower than 56, Qt draws square corners
    return frame, layout


class Message(QFrame):
    """A message with an icon and a color. Hidden while there is no text."""

    def __init__(self, small: bool = False):
        """small makes it a short status next to other text."""
        super().__init__()
        self.setObjectName("message")
        self.small = small
        self.kind = ""
        self.picture = QLabel()
        self.label = text_label() if small else FittedLabel()
        self.label.setWordWrap(not small)
        layout = QHBoxLayout(self)
        layout.setSpacing(8 if small else 12)
        layout.addWidget(self.picture, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.label, 1)
        if small:  # as large as its text, never stretched
            self.setFixedHeight(34)
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            layout.setContentsMargins(10, 0, 14, 0)
        else:
            self.hide()

    def text(self) -> str:
        return self.label.text()

    def show_text(self, kind: str, text: str) -> None:
        """Show the text. kind is a key of theme.MESSAGES."""
        self.set_content(kind, text)
        self.show()

    def set_content(self, kind: str, text: str) -> None:
        self.kind = kind
        self.label.setText(text)
        self.setAccessibleName(text)
        self.apply_colors()

    def apply_colors(self) -> None:
        if not self.kind:
            return
        names = (TAGS if self.small else MESSAGES)[self.kind]
        color, background, border = (colors.get(name, "transparent") for name in names[:3])
        in_field = self.kind == "field"
        size = 18 if self.small or in_field else 22
        self.picture.setPixmap(pixmap(names[3], color, size))
        if not self.small:
            self.layout().setContentsMargins(*((0, 2, 0, 2) if in_field else (22, 8, 22, 8)))
        self.setStyleSheet(
            f"#message {{ background: {background}; border: 1px solid {border};"
            f" border-radius: {17 if self.small else 0 if in_field else 26}px; }}"
            f" QLabel {{ color: {color}; font-weight: 600;"
            f" font-size: {15 if self.small or in_field else 17}px; }}")
        if not self.small:
            self.label.lowest = 0 if in_field else 34  # 52 with the space around it
            self.label.fit()

    def clear_text(self) -> None:
        self.label.clear()
        self.hide()


def status(kind: str, text: str) -> Message:
    """Create a short status, such as "Active". kind is a key of theme.TAGS.

    It appears together with the page it is put in. Calling show() here would
    open it as a separate window for a moment, and take the keyboard focus.
    """
    widget = Message(small=True)
    widget.set_content(kind, text)
    return widget


ROW, GAP = 68, 8  # height of a row in a list, and the space below it


class RowPainter(QStyledItemDelegate):
    """Draws one row of a PersonList as a rounded card.

    A MedDesk number is shown in a circle on the left. Another number, such as
    the one of a server, is longer and is shown on the right.
    """

    def sizeHint(self, _option, index) -> QSize:
        note = index.data(Qt.ItemDataRole.UserRole + 1)[3]
        return QSize(200, ROW + GAP + (17 if note else 0))

    def paint(self, painter, option, index) -> None:  # Qt calls this for each row
        first, second, number, note = index.data(Qt.ItemDataRole.UserRole + 1)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        focused = bool(option.state & QStyle.StateFlag.State_HasFocus)
        ink = colors["bg"] if selected else colors["ink"]
        muted = colors["bg"] if selected else colors["muted"]
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        edge = 2 if focused else 0  # room for the focus ring
        area = QRectF(option.rect).adjusted(edge, 4 + edge, -4 - edge, 4 - GAP - edge)
        painter.setPen(QPen(QColor(colors["border"]), 3) if focused else Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colors["ink" if selected else "hover" if hovered else "card"]))
        painter.drawRoundedRect(area, 24, 24)

        def write(where: QRectF, text: str, size: int, weight: int, color: str, side) -> float:
            """Write one line, cut with ... if it is too long. Return its width."""
            font = QFont("Figtree")
            font.setPixelSize(size)
            font.setWeight(QFont.Weight(weight))
            painter.setFont(font)
            painter.setPen(QColor(color))
            shown = painter.fontMetrics().elidedText(
                text, Qt.TextElideMode.ElideRight, int(where.width()))
            painter.drawText(where, side | Qt.AlignmentFlag.AlignVCenter, shown)
            return painter.fontMetrics().horizontalAdvance(shown)

        left, center = Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignHCenter
        lines = area.adjusted(20, 0, -18, 0)
        if number.startswith("ID "):
            disc = QRectF(area.left() + 8, area.center().y() - 26, 52, 52)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colors["button" if selected else "field"]))
            painter.drawEllipse(disc)
            inside = colors["white"] if selected else colors["ink"]
            write(QRectF(disc.left(), disc.top() + 9, 52, 14), "ID", 12, 500, inside, center)
            digits = number[3:]
            write(QRectF(disc.left(), disc.top() + 22, 52, 21), digits,
                  18 if len(digits) < 5 else 13, 700, inside, center)
            lines.setLeft(disc.right() + 14)
        elif number:
            width = write(lines, number, 15, 500, ink, Qt.AlignmentFlag.AlignRight)
            lines.setRight(lines.right() - width - 12)
        top = area.center().y() - (32 if note else 21)
        write(QRectF(lines.left(), top, lines.width(), 22), first, 17, 600, ink, left)
        write(QRectF(lines.left(), top + 22, lines.width(), 20), second, 15, 400, muted, left)
        if note:
            draw_icon(painter, "warning", muted, QRectF(lines.left(), top + 44, 16, 16))
            write(QRectF(lines.left() + 22, top + 42, lines.width() - 22, 20), note, 15, 600,
                  muted, left)
        painter.restore()


class PersonList(QListWidget):
    """A list of people. The value of a row is its number."""

    def __init__(self, name: str):
        super().__init__()
        self.setAccessibleName(name)
        self.setItemDelegate(RowPainter(self))
        self.setMouseTracking(True)  # so that a row reacts to the mouse
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)

    def add_person(self, value, first: str, second: str, number: str = "",
                   note: str = "") -> QListWidgetItem:
        """note is a third line for a warning."""
        full_text = ", ".join(part for part in (first, second, number, note) if part)
        item = QListWidgetItem(full_text)  # what a screen reader says
        item.setToolTip(full_text)         # a very long name is cut in the row
        item.setData(Qt.ItemDataRole.UserRole, value)
        item.setData(Qt.ItemDataRole.UserRole + 1, (first, second, number, note))
        self.addItem(item)
        return item

    def selected_value(self):
        """Return the value of the highlighted row, or None.

        Not currentItem(): when the list gets the keyboard focus, Qt makes the
        first row current without highlighting it, so nobody chose it.
        """
        items = self.selectedItems()
        return items[0].data(Qt.ItemDataRole.UserRole) if items else None


class AllergyBanner(Message):
    """The allergies. Its three states never look alike: red, plain or outlined."""
    KINDS = {"recorded": "alert", "none_known": "none", "not_recorded": "warning"}

    def show_patient(self, patient: dict) -> None:
        self.show_text(self.KINDS[patient["allergy_status"]], allergy_summary(patient))

    def apply_colors(self) -> None:
        super().apply_colors()
        self.label.setStyleSheet("font-size: 19px; font-weight: 700;")
        self.label.fit()


class Wristband(QFrame):
    """The card at the top of a patient: who is this, and which allergies?

    It stays outside every scroll area, so it is always visible.
    """

    def __init__(self):
        super().__init__()
        self.setObjectName("identity")
        self.name = TwoWeights(36)
        self.birth = TwoWeights(17, 400, 600)
        self.number = TwoWeights(17, 400, 600)
        self.allergies = AllergyBanner()
        facts = QHBoxLayout()
        facts.setSpacing(20)
        facts.addWidget(self.birth)
        facts.addWidget(self.number)
        facts.addStretch()
        for label in (self.birth, self.number):
            label.setWordWrap(False)
        text = QVBoxLayout()
        text.setContentsMargins(6, 0, 6, 0)
        text.setSpacing(4)
        text.addWidget(self.name)
        text.addLayout(facts)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 18)
        layout.setSpacing(9)
        layout.addLayout(text)
        layout.addWidget(self.allergies)

    def show_patient(self, patient: dict) -> None:
        birth_date = date.fromisoformat(patient["birth_date"])
        age = age_on(birth_date, clinic_today())
        self.name.show_parts(patient["first_name"], patient["last_name"])
        self.birth.show_parts("Born", f"{display_date(birth_date)} ({age} years)")
        self.number.show_parts("Patient ID", str(patient["patient_id"]))
        self.allergies.show_patient(patient)


class PillChoice(QFrame):
    """A few options in one rounded bar. The chosen one is highlighted.

    The arrow keys change the choice. With selected=None nothing is chosen yet.
    """
    changed = Signal()

    def __init__(self, options: dict, selected=None, name: str = ""):
        """options is {value: text}. name is what a screen reader says."""
        super().__init__()
        self.setProperty("role", "pills")
        self.setAccessibleName(name)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.group = QButtonGroup(self)  # only one can be checked at a time
        self.buttons = {}
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)
        for value, text in options.items():
            item = button(text, self.changed.emit)
            item.setCheckable(True)
            self.buttons[value] = item
            self.group.addButton(item)
            layout.addWidget(item)
        self.setFocusProxy(next(iter(self.buttons.values())))
        self.select_value(selected)

    def value(self):
        """Return the chosen value, or None."""
        return next((value for value, item in self.buttons.items() if item.isChecked()), None)

    def select_value(self, value) -> None:
        self.group.setExclusive(False)  # otherwise Qt refuses to uncheck the last one
        for key, item in self.buttons.items():
            item.setChecked(key == value)
        self.group.setExclusive(True)


class PillTabs(QWidget):
    """Pages with a rounded bar above them, one page visible at a time."""

    def __init__(self, name: str, tabs: list[tuple[str, QWidget]]):
        super().__init__()
        self.pages = QStackedWidget()
        self.pills = PillChoice({position: text for position, (text, _page) in enumerate(tabs)},
                                0, name)
        for _text, page in tabs:
            self.pages.addWidget(page)
        self.pills.changed.connect(lambda: self.pages.setCurrentIndex(self.pills.value()))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(self.pills)
        layout.addWidget(self.pages, 1)

    def set_text(self, page: QWidget, text: str) -> None:
        self.pills.buttons[self.pages.indexOf(page)].setText(text)

    def open(self, page: QWidget) -> None:
        self.pages.setCurrentWidget(page)
        self.pills.select_value(self.pages.indexOf(page))


class Question(QDialog):
    """A dark panel that asks before an important step."""

    def __init__(self, parent, title: str, text: str, action: str, keep: str, danger: bool):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)  # for the round corners
        self.setWindowTitle(title)  # a screen reader says it
        panel = QFrame(objectName="question")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        question, _, details = text.partition("\n\n")
        self.labels = [text_label(question, "strong")]
        if details:
            self.labels.append(text_label(details))
        for label in self.labels:
            label.setFixedWidth(560)
            layout.addWidget(label)
        self.keep = button(keep, self.reject)
        self.agree = button(action, self.accept, primary=not danger, danger=danger)
        row = QHBoxLayout()
        row.setContentsMargins(0, 8, 0, 0)
        row.setSpacing(12)
        row.addStretch()
        row.addWidget(self.keep)
        row.addWidget(self.agree)
        layout.addLayout(row)
        outside = QVBoxLayout(self)
        outside.setContentsMargins(0, 0, 0, 0)
        outside.addWidget(panel)
        self.keep.setDefault(True)
        self.keep.setFocus()


def confirm(parent, title: str, text: str, action: str, keep: str = "Cancel",
            danger: bool = False) -> bool:
    """Ask before an important step. Return True if the user agrees.

    keep is the text of the button that changes nothing. It is the default, so
    pressing Enter by accident does nothing. If the page is hidden, for example
    because the screen is locked, nothing is asked and the answer is no.
    danger makes the other button red, for a step that blocks somebody.
    """
    if not parent.isVisible():
        return False
    return Question(parent, title, text, action, keep, danger).exec() == QDialog.DialogCode.Accepted
