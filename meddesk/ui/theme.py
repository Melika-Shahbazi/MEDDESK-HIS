"""Colors, font and style of the whole interface, in one place."""
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase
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

# kind -> (text color, background, icon). Never color alone: always an icon
# and words too.
STATUS = {
    "alert": ("#A3201D", "#FCEDEC", "⚠"),
    "warning": ("#7A4B00", "#FFF4DC", "?"),
    "ok": ("#1C6440", "#E8F5EE", "✓"),
    "info": (INK, SELECTED, "i"),
}

FONT_FOLDER = Path(__file__).with_name("fonts")

STYLE = f"""
QWidget {{ background: {PAPER}; color: {INK}; font-size: 16px; }}
QLabel {{ background: transparent; }}
QLabel[role="title"] {{ font-size: 26px; font-weight: bold; }}
QLabel[role="heading"] {{ font-size: 18px; font-weight: bold; }}
QLabel[role="muted"] {{ color: {MUTED_INK}; }}

QLineEdit, QListWidget {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 4px; padding: 2px;
}}
QLineEdit {{ min-height: 38px; padding-left: 10px; }}
QListWidget {{ outline: 0; }}  /* no second box inside the focused list */
QListWidget::item {{
    padding: 8px 10px; border-bottom: 1px solid {PAPER}; border-left: 5px solid {SURFACE};
}}
QListWidget::item:selected {{
    background: {SELECTED}; color: {INK}; border-left: 5px solid {PETROL};
}}
/* The padding shrinks by the same amount, so nothing moves on focus. */
QLineEdit:focus, QListWidget:focus {{ border: 3px solid {FOCUS}; padding: 0px; }}
QLineEdit:focus {{ padding-left: 8px; }}

QPushButton {{
    min-height: 38px; padding: 0 18px; border-radius: 4px;
    background: {SURFACE}; color: {PETROL}; border: 3px solid {PETROL}; font-weight: bold;
}}
QPushButton[role="primary"] {{ background: {PETROL}; color: white; }}
QPushButton:focus {{ border-color: {FOCUS}; }}
QPushButton:disabled {{
    background: {PAPER}; color: {MUTED_INK}; border: 3px dashed {BORDER};
}}

#navigation, #navigation QLabel {{ background: {NAVY}; color: white; }}
#navigation QPushButton {{
    background: {NAVY}; color: white; border: 3px solid {NAVY}; text-align: left;
}}
#navigation QPushButton:checked {{ background: {SURFACE}; color: {NAVY}; }}
#navigation QPushButton:focus {{ border-color: #F2A97F; }}
QScrollArea {{ border: none; }}
"""


def apply_theme(application: QApplication) -> None:
    """Load the bundled font and style the application."""
    for file in sorted(FONT_FOLDER.glob("*.ttf")):
        if QFontDatabase.addApplicationFont(str(file)) == -1:  # -1 means failure
            raise RuntimeError(f"Cannot load the font {file.name}")
    application.setStyle("Fusion")  # the same look on every computer
    application.setFont(QFont("Atkinson Hyperlegible"))
    application.setStyleSheet(STYLE)
