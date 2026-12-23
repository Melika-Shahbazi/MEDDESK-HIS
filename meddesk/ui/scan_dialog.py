"""The viewer for one CT scan."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QScrollArea, QSizePolicy, QSlider,
                               QVBoxLayout, QWidget)

from meddesk.scans import WINDOWS, slice_picture
from meddesk.ui.form import Choice, Field
from meddesk.ui.widgets import Message, Wristband, button, card, text_label


class SliceView(QWidget):
    """Draws one slice as large as possible, with the sides of the patient."""
    wheel_moved = Signal(int)  # +1 or -1 slice

    def __init__(self):
        super().__init__()
        self.setMinimumSize(320, 320)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.image = None
        self.wheel_rest = 0

    def show_slice(self, gray, shape: float, letters: dict[str, str]) -> None:
        """gray is a table of 0 to 255. shape is real height divided by real width."""
        rows, columns = gray.shape
        # copy(): the image must not point to memory that numpy frees later
        self.image = QImage(gray.tobytes(), columns, rows, columns,
                            QImage.Format.Format_Grayscale8).copy()
        self.shape, self.letters = shape, letters
        self.update()

    def paintEvent(self, _event) -> None:  # Qt calls this to draw
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("black"))
        if self.image is not None:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            width = min(self.width(), self.height() / self.shape)
            height = width * self.shape
            painter.drawImage(QRectF((self.width() - width) / 2, (self.height() - height) / 2,
                                     width, height), self.image)
            font = painter.font()
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(QColor("#FFD766"))  # easy to see on black and on gray
            area = self.rect().adjusted(12, 8, -12, -8)
            for side, where in [
                ("left", Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                ("right", Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                ("top", Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter),
                ("bottom", Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignHCenter),
            ]:
                painter.drawText(area, where, self.letters[side])
        painter.end()

    def wheelEvent(self, event) -> None:
        """One step of a mouse wheel is 120. A trackpad sends many small numbers."""
        self.wheel_rest += event.angleDelta().y()
        steps = int(self.wheel_rest / 120)
        self.wheel_rest -= steps * 120
        if steps:
            self.wheel_moved.emit(steps)
        event.accept()


class ScanDialog(QDialog):
    """Shows a scan under the wristband of the open patient.

    If the files belong to someone else, a warning comes first, and the images
    stay hidden until the doctor asks for them.
    """

    def __init__(self, parent, patient: dict, scan: dict):
        super().__init__(parent)
        self.scan = scan
        self.setWindowTitle("Scan")
        self.resize(1080, 820)

        wristband = Wristband()
        wristband.show_patient(patient)
        self.identity = Message()
        self.gap = Message()
        self.view = SliceView()
        self.view.wheel_moved.connect(lambda steps: self.slider.setValue(self.slider.value() + steps))
        self.position = text_label("", "label")
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName("Slice")
        self.slider.setRange(1, len(scan["images"]))
        self.slider.setPageStep(5)
        self.slider.setValue((len(scan["images"]) + 1) // 2)
        self.slider.valueChanged.connect(lambda _value: self.show_slice())

        names = [(f"{name} (center {center}, width {width})", name)
                 for name, (center, width) in WINDOWS.items()]
        self.window = Field("Brightness for", Choice(names),
                            "The range of Hounsfield units shown in gray", required=True)
        self.window.control.select_value("Soft tissue")
        self.window.control.currentIndexChanged.connect(lambda _index: self.show_slice())

        images = QWidget()
        left = QVBoxLayout(images)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(6)
        left.addWidget(self.view, 1)
        left.addWidget(self.position)
        left.addWidget(self.slider)
        self.images = images
        self.show_button = button("Show the images anyway", self.show_images, danger=True)
        self.hidden = QWidget()
        hidden_layout = QVBoxLayout(self.hidden)
        hidden_layout.addStretch()
        hidden_layout.addWidget(text_label("The images are hidden, because they may belong "
                                           "to another person.", "heading"))
        hidden_layout.addWidget(self.show_button, 0, Qt.AlignmentFlag.AlignLeft)
        hidden_layout.addStretch()

        frame, facts = card()
        facts.addWidget(text_label("What the files say", "heading"))
        for label, value in scan["facts"]:
            pair = QVBoxLayout()
            pair.setSpacing(0)
            pair.addWidget(text_label(label, "muted"))
            pair.addWidget(text_label(value))
            facts.addLayout(pair)
        facts.addStretch()
        side = QScrollArea()  # the facts scroll in a low window
        side.setWidgetResizable(True)
        side.setWidget(frame)
        right = QVBoxLayout()
        right.setSpacing(14)
        right.addWidget(self.window)
        right.addWidget(side, 1)

        content = QHBoxLayout()
        content.setSpacing(24)
        content.addWidget(images, 5)
        content.addWidget(self.hidden, 5)
        content.addLayout(right, 3)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(12)
        layout.addWidget(wristband)
        layout.addWidget(self.identity)
        layout.addWidget(self.gap)
        layout.addWidget(text_label(f"{scan['description']}. Not for diagnosis.", "muted"))
        layout.addLayout(content, 1)
        close = button("Close scan", self.reject)
        layout.addWidget(close, 0, Qt.AlignmentFlag.AlignLeft)

        problems = scan["identity_problems"]
        if problems:
            self.identity.show_text("alert", "Check the patient. " + " ".join(problems))
        if scan["gap_warning"]:
            self.gap.show_text("warning", scan["gap_warning"])
        images.setVisible(not problems)
        self.window.setVisible(not problems)
        self.hidden.setVisible(bool(problems))
        (self.show_button if problems else self.slider).setFocus()
        if not problems:
            self.show_slice()

    def show_images(self) -> None:
        """Show the images of a scan with a warning. The warning stays."""
        self.hidden.hide()
        self.images.show()
        self.window.show()
        self.slider.setFocus()
        self.show_slice()

    def show_slice(self) -> None:
        number = self.slider.value()
        center, width = WINDOWS[self.window.control.currentData()]
        self.view.show_slice(slice_picture(self.scan, number - 1, center, width),
                             self.scan["shape"], self.scan["letters"])
        text = (f"Slice {number} of {len(self.scan['images'])}, "
                f"position {self.scan['positions'][number - 1]:.0f} mm")
        self.position.setText(text)
        self.slider.setAccessibleDescription(text)
