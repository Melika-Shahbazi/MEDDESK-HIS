"""Admin: who did what, and when."""
from datetime import datetime

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import (QHBoxLayout, QLineEdit, QStyledItemDelegate, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from meddesk.access import REFUSED, audit_entries
from meddesk.clock import display_date
from meddesk.ui.form import Choice, Field
from meddesk.ui.icons import draw_icon
from meddesk.ui.tables import admin_page, data_table, strong_item
from meddesk.ui.theme import colors
from meddesk.ui.widgets import PillChoice, button, text_label
from meddesk.users import list_users

LIMIT = 500  # lines on the screen
ACTION = 2   # the column with the action


class ActionPainter(QStyledItemDelegate):
    """Draws the action of a line. A refused one becomes a red tag with an icon."""

    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        if option.text in REFUSED:
            option.text = ""  # paint() below draws it

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        if index.data() in REFUSED:
            size.setWidth(200)  # the tag is wider than plain text
        return size

    def paint(self, painter, option, index) -> None:  # Qt calls this for each cell
        super().paint(painter, option, index)
        text = index.data()
        if text not in REFUSED:
            return
        font = QFont("Figtree")
        font.setPixelSize(15)
        font.setWeight(QFont.Weight.DemiBold)
        width = QFontMetrics(font).horizontalAdvance(text) + 50
        tag = QRectF(option.rect.left() + 8, option.rect.center().y() - 17, width, 34)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colors["red"]))
        painter.drawRoundedRect(tag, 17, 17)
        draw_icon(painter, "warning", colors["white"],
                  QRectF(tag.left() + 10, tag.center().y() - 9, 18, 18))
        painter.setFont(font)
        painter.setPen(QColor(colors["white"]))
        painter.drawText(tag.adjusted(36, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, text)
        painter.restore()


class AuditPage(QWidget):
    def __init__(self):
        super().__init__()
        users = [(user["full_name"], user["user_id"]) for user in list_users()]
        self.user = Field("User", Choice(users, first="All users"), required=True)
        self.patient = Field("Patient ID", QLineEdit(), required=True)
        self.patient.control.setPlaceholderText("All patients")
        self.user.control.currentIndexChanged.connect(lambda _index: self.refresh())
        self.patient.control.textChanged.connect(lambda _text: self.refresh())

        self.show_only = PillChoice({False: "All events", True: "Refused only"}, False, "Events")
        self.show_only.changed.connect(self.refresh)
        self.count = text_label(role="muted")
        self.count.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        above = QHBoxLayout()
        above.setSpacing(16)
        above.addWidget(self.show_only)
        above.addWidget(self.count, 1)
        above.addWidget(button("Refresh", self.refresh))
        self.table = data_table("Audit log", ["Date and time, newest first", "User", "Action",
                                              "Patient ID", "Detail"], stretch=[1, 4], height=58)
        self.table.setItemDelegateForColumn(ACTION, ActionPainter(self))

        right = QVBoxLayout()
        right.setSpacing(16)
        right.addLayout(above)
        right.addWidget(self.table, 1)
        admin_page(self, "Who did what", "Audit log", [self.user, self.patient],
                   "Nobody can change or delete a line in this application.", right)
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
                                self.user.control.currentData(), LIMIT, self.show_only.value())
        self.table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            at = datetime.fromisoformat(entry["at"])
            self.table.setItem(row, 0, strong_item(f"{display_date(at.date())}, {at:%H:%M:%S}", 17))
            values = (entry["name"], entry["action"], str(entry["patient_id"] or "None"),
                      entry["detail"] or "")
            for column, text in enumerate(values, start=1):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                self.table.setItem(row, column, item)
        self.count.setText("Nothing matches." if not entries
                           else f"The newest {LIMIT} lines" if len(entries) == LIMIT
                           else f"{len(entries)} line{'s' if len(entries) > 1 else ''}")
