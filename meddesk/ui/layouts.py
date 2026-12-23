"""Helpers for parts of a page that scroll or are filled again."""
from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtWidgets import QScrollArea, QSizePolicy, QVBoxLayout, QWidget


def scrolling_tab() -> tuple[QScrollArea, QVBoxLayout]:
    """Create a part that scrolls. Return it with the layout to fill."""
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


class ShrinkingArea(QScrollArea):
    """As high as its content. In a low window it gets smaller, and scrolls."""

    def __init__(self, content: QWidget):
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.setMinimumHeight(1)
        self.setWidget(content)
        content.installEventFilter(self)

    def sizeHint(self) -> QSize:
        content = self.widget()
        height = max(content.minimumHeight(), content.sizeHint().height(),
                     content.heightForWidth(self.viewport().width()))
        return QSize(content.sizeHint().width(), height)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.updateGeometry()  # another width can need another height

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.LayoutRequest:  # the content changed
            self.updateGeometry()
        return super().eventFilter(watched, event)
