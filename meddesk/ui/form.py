"""Parts of a form: a field with its label, hint and error message."""
from datetime import date

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QHBoxLayout, QLineEdit,
                               QPlainTextEdit, QRadioButton, QScrollArea, QVBoxLayout, QWidget)

from meddesk.clock import display_date, parse_date
from meddesk.ui.widgets import Message, text_label


class Choice(QComboBox):
    """A drop-down list that the mouse wheel cannot change by accident."""

    def __init__(self, options: list[tuple[str, object]], first: str | None = None):
        """options is a list of (text, value). first is shown before a choice."""
        super().__init__()
        if first is not None:
            self.addItem(first, None)
        for text, value in options:
            self.addItem(text, value)

    def wheelEvent(self, event) -> None:
        event.ignore()  # the page scrolls instead

    def select_value(self, value) -> None:
        """Select a value. One that is not in the list is added, never lost."""
        if value is not None and self.findData(value) == -1:
            self.addItem(str(value), value)
        self.setCurrentIndex(max(0, self.findData(value)))


class TextArea(QPlainTextEdit):
    """A text box of a few lines. Tab goes to the next field."""

    def __init__(self):
        super().__init__()
        self.setTabChangesFocus(True)
        self.setFixedHeight(84)


class Field(QWidget):
    """An input with a label above it, and a hint and an error below it."""

    def __init__(self, label: str, control: QWidget, hint: str = "", required: bool = False):
        super().__init__()
        self.control = control
        self.label = text_label(label, "label")
        self.label.setBuddy(control)
        control.setAccessibleName(label if required else f"{label} (optional)")
        self.title = QHBoxLayout()
        self.title.setSpacing(5)
        self.title.addWidget(self.label)
        if not required:
            self.title.addWidget(text_label("(optional)", "muted"))
            self.title.addStretch()
            self.label.setWordWrap(False)
        self.hint = text_label(hint, "muted")
        if not hint:  # never show(): it would open as a window of its own here
            self.hint.hide()
        self.error = Message()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addLayout(self.title)
        for widget in (control, self.hint, self.error):
            layout.addWidget(widget)
        layout.addStretch()

    def show_error(self, text: str) -> None:
        self.error.show_text("field", text)
        self.set_border(True)
        self.control.setAccessibleDescription(text)  # for screen readers

    def set_border(self, wrong: bool) -> None:
        """Give the input a red border, or the normal one."""
        self.control.setProperty("wrong", wrong)
        self.control.style().unpolish(self.control)  # read the style sheet again
        self.control.style().polish(self.control)

    def clear_error(self) -> None:
        self.error.clear_text()
        self.set_border(False)
        self.control.setAccessibleDescription(self.hint.text())


class DateField(Field):
    """A typed date. It shows how MedDesk understood it, so mistakes are seen."""

    def __init__(self, label: str, describe=display_date):
        """describe turns the date into the text shown below the field."""
        super().__init__(label, QLineEdit(), "Day, month, year. Example: 05 04 1990", required=True)
        self.example = self.hint.text()
        self.describe = describe
        self.control.textChanged.connect(lambda _text: self.show_meaning())

    def value(self) -> date | None:
        return parse_date(self.control.text())

    def show_meaning(self) -> None:
        day = self.value()
        self.hint.setText(self.describe(day) if day else self.example)


class RadioChoice(QWidget):
    """A few options next to each other. One is always selected."""
    changed = Signal()

    def __init__(self, options: dict[str, str], selected: str):
        """options is {value: text}."""
        super().__init__()
        self.group = QButtonGroup(self)
        self.buttons = {}
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        for value, text in options.items():
            self.buttons[value] = QRadioButton(text)
            self.group.addButton(self.buttons[value])
            layout.addWidget(self.buttons[value], 1)
        self.buttons[selected].setChecked(True)
        self.group.buttonToggled.connect(lambda _button, _checked: self.changed.emit())
        self.setFocusProxy(self.buttons[selected])

    def select_value(self, value: str) -> None:
        self.buttons[value].setChecked(True)

    def value(self) -> str:
        return next(value for value, item in self.buttons.items() if item.isChecked())


def show_errors(fields: dict[str, Field], errors: dict[str, str]) -> None:
    """Show each error next to its field, and go to the first wrong field."""
    for name, field in fields.items():
        if name in errors:
            field.show_error(errors[name])
        else:
            field.clear_error()
    wrong = [field for name, field in fields.items() if name in errors]
    if wrong:
        wrong[0].control.setFocus(Qt.FocusReason.OtherFocusReason)


def show_first_error(scroll: QScrollArea, fields: dict[str, Field], errors: dict[str, str]) -> None:
    """Scroll to the first wrong field, with its message."""
    first = next(field for name, field in fields.items() if name in errors)
    # Wait until Qt has made room for the messages.
    QTimer.singleShot(0, first, lambda: scroll.ensureWidgetVisible(first))
