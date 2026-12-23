"""What the two pages of the admin share: their layout and their tables."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QSizePolicy, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from meddesk.ui.cards import CutCard
from meddesk.ui.widgets import text_label


def data_table(name: str, headings: list[str], stretch: list[int],
               height: int = 78) -> QTableWidget:
    """Create a read-only table. The columns in stretch share the free width."""
    table = QTableWidget(0, len(headings))
    table.setAccessibleName(name)
    table.setHorizontalHeaderLabels(headings)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setTabKeyNavigation(False)  # Tab leaves the table, arrows move inside
    table.setShowGrid(False)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(height)
    header = table.horizontalHeader()
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    header.setHighlightSections(False)
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    for column in stretch:
        header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
    return table


def strong_item(text: str, size: int) -> QTableWidgetItem:
    """Create a cell with stronger text."""
    font = QFont("Figtree")
    font.setPixelSize(size)
    font.setWeight(QFont.Weight.DemiBold)
    item = QTableWidgetItem(text)
    item.setFont(font)
    item.setToolTip(text)
    return item


def admin_page(page: QWidget, first: str, second: str, widgets: list[QWidget], rule: str,
               right: QVBoxLayout) -> None:
    """Fill a page: heading, widgets and a dark card with a rule on the left."""
    left = QVBoxLayout()
    left.setSpacing(0)
    for text, weight in ((first, 300), (second, 700)):
        label = text_label(text)
        label.setStyleSheet(f"font-size: 46px; font-weight: {weight};")
        left.addWidget(label)
    for widget in widgets:
        left.addSpacing(20)
        widget.setSizePolicy(widget.sizePolicy().horizontalPolicy(), QSizePolicy.Policy.Maximum)
        left.addWidget(widget)
    note = CutCard("ink", "lock")
    note.setMinimumHeight(184)
    note.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
    text = text_label(rule, "rule")
    note_layout = QVBoxLayout(note)
    note_layout.setContentsMargins(28, 22, 28, 80)  # the text stays above the cut corner
    note_layout.addWidget(text)
    note_layout.addStretch()
    left.addSpacing(24)
    left.addWidget(note)
    left.addStretch()

    layout = QHBoxLayout(page)
    layout.setContentsMargins(0, 8, 0, 0)
    layout.setSpacing(32)
    layout.addLayout(left, 1)
    layout.addLayout(right, 3)
