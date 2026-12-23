"""Colors, font and style of the whole interface, in one place."""
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

# Contrast with the background it is used on is given as x:1. Text needs 4.5.
PAPER = "#F3F6F7"
SURFACE = "#FFFFFF"
INK = "#16242B"          # 14.6 on paper
MUTED_INK = "#4A5D66"    # 6.3 on paper
PETROL = "#1F5F6B"       # white text on it: 7.2
NAVY = "#17343D"         # navigation
BORDER = "#7F939B"       # 3.2, enough for the edge of a control
FOCUS = "#B4460F"        # 5.5
SELECTED = "#DCE9EC"     # light petrol behind a selected row

LINE = "#DCE4E7"         # decoration only: edges of cards and rows

# kind -> (text color, background, icon). Never color alone: always an icon
# and words too.
STATUS = {
    "alert": ("#A3201D", "#FCEDEC", "alert"),
    "warning": ("#7A4B00", "#FFF4DC", "unknown"),
    "ok": ("#1C6440", "#E8F5EE", "ok"),
    "info": (INK, SELECTED, "info"),
    "off": (MUTED_INK, "#EDF1F3", "lock"),
}

FONT_FOLDER = Path(__file__).with_name("fonts")
ICON_FOLDER = Path(__file__).with_name("icons")
ARROW = Path(__file__).with_name("arrow-down.svg").as_posix()

# On focus a border grows from 1 to 3 pixels, and the padding shrinks by the
# same 2 pixels, so that nothing moves.
STYLE = f"""
QWidget {{ color: {INK}; font-size: 16px; }}
QLabel {{ background: transparent; }}
QLabel[role="title"] {{ font-size: 28px; font-weight: bold; }}
QLabel[role="heading"] {{ font-size: 18px; font-weight: bold; }}
QLabel[role="label"] {{ font-size: 15px; font-weight: bold; }}
QLabel[role="muted"] {{ color: {MUTED_INK}; font-size: 15px; }}
QFrame[role="card"] {{
    background: {SURFACE}; border: 1px solid {LINE}; border-radius: 10px;
}}

QLineEdit, QListWidget, QPlainTextEdit, QComboBox, QTableWidget {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 6px; padding: 2px;
}}
QLineEdit, QComboBox {{ min-height: 38px; padding-left: 10px; }}
QPlainTextEdit {{ padding: 4px 8px; }}
QLineEdit:focus, QListWidget:focus, QComboBox:focus, QTableWidget:focus {{
    border: 3px solid {FOCUS}; padding: 0px;
}}
QLineEdit:focus, QComboBox:focus {{ padding-left: 8px; }}
QPlainTextEdit:focus {{ border: 3px solid {FOCUS}; padding: 2px 6px; }}
QListWidget, QTableWidget {{ border-color: {LINE}; outline: 0; }}
QComboBox QAbstractItemView {{
    background: {SURFACE}; selection-background-color: {SELECTED}; selection-color: {INK};
}}
QComboBox::drop-down {{ border: none; width: 34px; }}
QComboBox::down-arrow {{ image: url("{ARROW}"); width: 14px; height: 14px; }}

QHeaderView {{ background: {SURFACE}; }}
QHeaderView::section {{
    background: {SURFACE}; color: {MUTED_INK}; font-size: 15px; font-weight: normal;
    border: none; border-bottom: 1px solid {LINE}; padding: 10px 14px;
}}
QTableWidget::item {{ border-bottom: 1px solid {LINE}; padding: 0 14px; }}
QTableWidget::item:selected {{ background: {SELECTED}; color: {INK}; }}

QRadioButton {{ min-height: 38px; padding: 0 6px; border: 3px solid transparent; }}
QRadioButton:focus {{ border: 3px solid {FOCUS}; border-radius: 6px; }}
QRadioButton::indicator {{
    width: 16px; height: 16px; border: 2px solid {MUTED_INK}; border-radius: 10px;
    background: {SURFACE};
}}
QRadioButton::indicator:checked {{ width: 8px; height: 8px; border: 6px solid {PETROL}; }}

QPushButton {{
    min-height: 42px; padding: 0 16px; border-radius: 6px; font-weight: bold;
    background: {SURFACE}; color: {PETROL}; border: 1px solid {BORDER};
}}
QPushButton:hover {{ background: {SELECTED}; }}
QPushButton[role="primary"] {{ background: {PETROL}; color: white; border-color: {PETROL}; }}
QPushButton[role="primary"]:hover {{ background: {NAVY}; }}
QPushButton[role="danger"] {{ color: #A3201D; border-color: #A3201D; }}
QPushButton:focus {{ border: 3px solid {FOCUS}; padding: 0 14px; min-height: 38px; }}
QPushButton:disabled {{
    background: {PAPER}; color: {MUTED_INK}; border: 1px dashed {BORDER};
}}

QSlider {{ min-height: 44px; border: 3px solid transparent; border-radius: 6px; }}
QSlider:focus {{ border: 3px solid {FOCUS}; }}
QSlider::groove:horizontal {{ height: 6px; background: {BORDER}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {PETROL}; border-radius: 3px; }}
QSlider::handle:horizontal {{
    width: 24px; height: 24px; margin: -9px 0; border-radius: 12px; background: {PETROL};
}}

QTabWidget::pane {{ border: none; border-top: 1px solid {LINE}; }}
QTabBar::tab {{
    min-height: 40px; padding: 0 16px; color: {MUTED_INK};
    border: none; border-bottom: 4px solid transparent;
}}
QTabBar::tab:selected {{ color: {INK}; border-bottom: 4px solid {PETROL}; }}
QTabBar::tab:selected:focus {{ border-bottom: 4px solid {FOCUS}; background: {SELECTED}; }}

#navigation {{ background: {NAVY}; }}
#navigation QLabel {{ color: white; }}
#navigation QLabel[role="muted"] {{ color: #B9CDD3; }}
#navigation QPushButton {{
    background: {NAVY}; color: #DCE8EB; border: 1px solid {NAVY}; text-align: left;
    font-weight: normal; padding: 0 12px;
}}
#navigation QPushButton:hover {{ background: #24505C; }}
#navigation QPushButton:checked {{ background: {SURFACE}; color: {NAVY}; font-weight: bold; }}
#navigation QPushButton[role="small"] {{ border-color: #5E7F89; color: white; font-size: 15px; padding: 0 8px; }}
#navigation QPushButton:focus {{ border: 3px solid #F2A97F; padding: 0 10px; }}
#navigation QPushButton[role="small"]:focus {{ border: 3px solid #F2A97F; padding: 0 6px; }}
#separator {{ background: #3A5862; }}

QScrollArea {{ border: none; }}
QScrollBar:vertical {{ background: transparent; width: 14px; margin: 0; }}
QScrollBar::handle:vertical {{
    background: {BORDER}; border-radius: 5px; margin: 2px; min-height: 44px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
"""


def apply_theme(application: QApplication) -> None:
    """Load the bundled font and style the application."""
    for file in sorted(FONT_FOLDER.glob("*.ttf")):
        if QFontDatabase.addApplicationFont(str(file)) == -1:  # -1 means failure
            raise RuntimeError(f"Cannot load the font {file.name}")
    application.setStyle("Fusion")  # the same look on every computer
    application.setFont(QFont("Atkinson Hyperlegible"))
    palette = application.palette()  # colors of what the style sheet does not name
    palette.setColor(QPalette.ColorRole.Window, QColor(PAPER))
    palette.setColor(QPalette.ColorRole.Base, QColor(SURFACE))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text):
        palette.setColor(role, QColor(INK))
    application.setPalette(palette)
    application.setStyleSheet(STYLE)
