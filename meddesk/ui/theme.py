"""Colors, font and style of the whole interface, in one place.

There is a light and a dark mode. Everything reads the dictionary `colors`,
so switching the mode changes the values in it and draws everything again.
"""
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

LIGHT = {
    "bg": "#FFFFFF", "card": "#E7F5DC", "field": "#FFFFFF", "ink": "#1F2617",
    "muted": "#4A563C", "line": "#CFE1B9", "border": "#728156", "button": "#5C6A44",
    "button_hover": "#47542F", "icon_circle": "#728156", "hover": "#CFE1B9",
    "red": "#A3222B", "red_text": "#97202A", "focus": "#1F2617", "white": "#FFFFFF",
}
DARK = {
    "bg": "#12160D", "card": "#222A19", "field": "#0B0E07", "ink": "#F3F9ED",
    "muted": "#B6C99B", "line": "#3A462C", "border": "#88976C", "button": "#66744B",
    "button_hover": "#47542F", "icon_circle": "#728156", "hover": "#34402A",
    "red": "#B0303A", "red_text": "#FFB3AE", "focus": "#CFE1B9", "white": "#FFFFFF",
}
colors = dict(LIGHT)  # the colors in use now

# The login and the patient's page have a gradient with see-through panels.
# A panel color is (red, green, blue, opacity), each from 0 to 255.
GLASS_LIGHT = {
    "gradient": ((0, "#728156"), (0.34, "#98A77C"), (0.70, "#CFE1B9"), (1, "#E7F5DC")),
    "panel": (236, 248, 226, 194), "rim": (255, 255, 255, 217), "pale": (255, 255, 255, 158),
    "field": (255, 255, 255, 255), "hover": (255, 255, 255, 255), "muted": (59, 70, 48, 255),
}
GLASS_DARK = {
    "gradient": ((0, "#4A563A"), (0.45, "#2B3420"), (1, "#12160D")),
    "panel": (11, 14, 7, 133), "rim": (231, 245, 220, 46), "pale": (231, 245, 220, 26),
    "field": (11, 14, 7, 153), "hover": (231, 245, 220, 51), "muted": (207, 225, 185, 255),
}

# Departments keep their color in both modes, always with DARK_TEXT on it.
DARK_TEXT = "#1F2617"
DEPARTMENTS = {  # name -> (color, icon)
    "General Practice": ("#CFE1B9", "general_practice"),
    "Orthopedics": ("#B6C99B", "orthopedics"),
    "Cardiology": ("#98A77C", "cardiology"),
}
OTHER_DEPARTMENT = ("#CFE1B9", "person")
IMAGE_FOLDER = Path(__file__).with_name("images")
DEPARTMENT_IMAGES = {
    "General Practice": "general_practice_stethoscope.png",
    "Orthopedics": "orthopedics_runner.png",
    "Cardiology": "cardiology_heart.png",
}

# kind -> (text color, background, border, icon), as names in `colors`. Never
# color alone: always an icon and words too. Red is for allergies and errors only.
MESSAGES = {
    "alert": ("white", "red", "red", "warning"),
    "warning": ("ink", "field", "border", "warning"),
    "ok": ("bg", "ink", "ink", "check"),
    "info": ("ink", "card", "card", "info"),
    "none": ("ink", "field", "field", "check"),  # no known allergies
    "field": ("red_text", "", "", "warning"),  # the text below a wrong field
}
TAGS = {  # small statuses, such as "Active"
    "alert": ("white", "red", "red", "warning"),
    "warning": ("ink", "field", "border", "warning"),
    "ok": ("ink", "field", "field", "check"),
    "info": ("ink", "field", "field", "calendar"),
    "off": ("ink", "hover", "hover", "lock"),
}

FONT_FOLDER = Path(__file__).with_name("fonts")
ICON_FOLDER = Path(__file__).with_name("icons")
ARROWS = {name: Path(__file__).with_name(f"arrow-down-{name}.svg").as_posix()
          for name in ("light", "dark")}


def style_sheet(c: dict[str, str]) -> str:
    """Return the Qt style sheet for one dictionary of colors.

    Qt draws square corners when border-radius is more than half the height, so
    every round part has a fixed height. On focus a border grows to 3 pixels,
    and the inside shrinks by the same amount, so that nothing moves.
    """
    return f"""
QWidget {{ color: {c['ink']}; font-family: Figtree; font-size: 17px; }}
QLabel {{ background: transparent; }}
QLabel[role="title"] {{ font-size: 38px; font-weight: 700; }}
QLabel[role="heading"] {{ font-size: 24px; font-weight: 600; }}
QLabel[role="section"] {{ font-size: 21px; font-weight: 600; }}
QLabel[role="strong"] {{ font-weight: 600; }}
QLabel[role="label"] {{ font-size: 15px; font-weight: 600; }}
QLabel[role="muted"] {{ color: {c['muted']}; font-size: 15px; }}
QFrame[role="card"] {{ background: {c['card']}; border: none; border-radius: 28px; }}
#identity {{ background: {c['card']}; border-radius: 32px; }}

QLineEdit, QComboBox {{
    background: {c['field']}; border: 1px solid {c['border']}; border-radius: 26px;
    min-height: 50px; max-height: 50px; padding: 0 20px;
    selection-background-color: {c['button']}; selection-color: white;
}}
QLineEdit:focus, QComboBox:focus {{
    border: 3px solid {c['focus']}; min-height: 46px; max-height: 46px; padding: 0 18px;
}}
QLineEdit[wrong="true"], QPlainTextEdit[wrong="true"] {{ border: 2px solid {c['red_text']}; }}
QPlainTextEdit {{
    background: {c['field']}; border: 1px solid {c['border']}; border-radius: 26px;
    padding: 10px 16px;
}}
QPlainTextEdit:focus {{ border: 3px solid {c['focus']}; padding: 8px 14px; }}
QComboBox QAbstractItemView {{
    background: {c['field']}; selection-background-color: {c['hover']};
    selection-color: {c['ink']};
}}
QComboBox::drop-down {{ border: none; width: 44px; }}
QComboBox::down-arrow {{ image: url("{ARROWS['dark' if c is colors and is_dark() else 'light']}"); width: 14px; height: 14px; }}

QListWidget {{ background: transparent; border: none; outline: 0; }}
QTableWidget {{
    background: {c['card']}; border: 3px solid {c['card']}; border-radius: 28px;
    padding: 8px 12px; outline: 0;
}}
QTableWidget:focus {{ border-color: {c['focus']}; }}
QHeaderView {{ background: {c['card']}; }}
QHeaderView::section {{
    background: {c['card']}; color: {c['muted']}; font-size: 15px; font-weight: 500;
    border: none; border-bottom: 1px solid {c['line']}; padding: 10px 14px;
}}
QTableWidget::item {{ border-bottom: 1px solid {c['line']}; padding: 0 14px; }}
QTableWidget::item:selected {{ background: {c['hover']}; color: {c['ink']}; }}

QRadioButton {{
    background: {c['field']}; min-height: 46px; max-height: 46px; padding: 0 10px;
    border: 3px solid {c['field']}; border-radius: 26px; font-size: 16px; font-weight: 600;
    spacing: 8px;
}}
QRadioButton:hover {{ background: {c['hover']}; border-color: {c['hover']}; }}
QRadioButton:checked {{ background: {c['ink']}; color: {c['bg']}; border-color: {c['ink']}; }}
QRadioButton:focus {{ border-color: {c['border']}; }}
QRadioButton::indicator {{
    width: 20px; height: 20px; border: 2px solid {c['ink']}; border-radius: 12px;
    background: transparent;
}}
QRadioButton::indicator:checked {{  /* a ring with a dot in the middle */
    border-color: {c['bg']};
    background: qradialgradient(cx: 0.5, cy: 0.5, radius: 0.5, fx: 0.5, fy: 0.5,
        stop: 0 {c['bg']}, stop: 0.55 {c['bg']}, stop: 0.62 {c['ink']}, stop: 1 {c['ink']});
}}

QPushButton {{
    min-height: 52px; max-height: 52px; padding: 0 26px; border: none; border-radius: 26px;
    font-weight: 600; background: {c['card']}; color: {c['ink']};
}}
QPushButton:hover {{ background: {c['hover']}; }}
QPushButton:focus {{
    border: 3px solid {c['focus']}; min-height: 46px; max-height: 46px; padding: 0 23px;
}}
QFrame[role="card"] QPushButton, QTableWidget QPushButton {{ background: {c['field']}; }}
QFrame[role="card"] QPushButton:hover, QTableWidget QPushButton:hover {{
    background: {c['hover']};
}}
QPushButton[role="primary"], QFrame[role="card"] QPushButton[role="primary"] {{
    background: {c['button']}; color: white;
}}
QPushButton[role="primary"]:hover, QFrame[role="card"] QPushButton[role="primary"]:hover {{
    background: {c['button_hover']};
}}
QPushButton[role="danger"], QTableWidget QPushButton[role="danger"] {{
    background: transparent; color: {c['red_text']}; border: 2px solid {c['red_text']};
    min-height: 48px; max-height: 48px; padding: 0 24px;
}}
QPushButton[role="danger"]:hover, QTableWidget QPushButton[role="danger"]:hover {{
    background: {c['red']}; color: white; border-color: {c['red']};
}}
QPushButton[role="danger"]:focus {{
    border: 3px solid {c['focus']}; min-height: 46px; max-height: 46px; padding: 0 23px;
}}
QPushButton[role="round"] {{ min-width: 52px; max-width: 52px; padding: 0; }}
QPushButton[role="round"]:focus {{ min-width: 46px; max-width: 46px; }}
QPushButton[role="on-color"] {{
    background: transparent; color: {DARK_TEXT}; border: 2px solid {DARK_TEXT};
    border-radius: 22px; min-height: 40px; max-height: 40px; padding: 0 14px; font-size: 15px;
}}
QPushButton[role="on-color"]:hover {{ background: {DARK_TEXT}; color: white; }}
QPushButton[role="on-color"]:focus {{ background: {DARK_TEXT}; color: white; }}
QPushButton:disabled, QPushButton[role="primary"]:disabled {{
    background: {c['hover']}; color: {c['muted']};
}}

QPushButton[large="true"] {{ min-height: 60px; max-height: 60px; border-radius: 30px; font-size: 18px; }}
QPushButton[large="true"]:focus {{ min-height: 54px; max-height: 54px; }}
QPushButton[role="option"] {{
    min-height: 136px; max-height: 136px; border-radius: 28px; padding: 0; min-width: 100px;
}}
QPushButton[role="option"]:checked {{ background: {c['ink']}; }}
QPushButton[role="option"]:focus {{ min-height: 130px; max-height: 130px; border-color: {c['border']}; }}
QFrame[role="week"] {{ background: {c['card']}; border-radius: 34px; }}
QPushButton[role="day"] {{
    background: transparent; min-height: 74px; max-height: 74px; border-radius: 30px; padding: 0;
}}
QPushButton[role="day"]:hover {{ background: {c['hover']}; }}
QPushButton[role="day"]:checked {{ background: {c['field']}; }}
QPushButton[role="day"]:focus {{ min-height: 68px; max-height: 68px; }}
QPushButton[role="day"]:disabled {{ background: transparent; }}
QPushButton[role="slot"] {{
    min-height: 44px; max-height: 44px; border-radius: 22px; padding: 0; font-size: 16px;
}}
QPushButton[role="slot"]:checked {{ background: {c['button']}; color: white; }}
QPushButton[role="slot"]:focus {{ min-height: 38px; max-height: 38px; }}
QPushButton[role="slot"]:disabled {{
    background: transparent; color: {c['muted']}; border: 1px solid {c['line']};
    min-height: 42px; max-height: 42px; font-size: 14px; font-weight: 400;
}}

QPushButton[role="round"]:disabled {{ background: {c['card']}; }}
QToolButton[role="action"] {{
    background: transparent; border: 3px solid transparent; border-radius: 16px;
    font-size: 15px; font-weight: 500; padding: 0;
}}
QToolButton[role="action"]:focus {{ border-color: {c['focus']}; }}
QToolButton[role="action"]:disabled {{ color: {c['muted']}; }}

#menu {{ background: {c['card']}; border-radius: 30px; min-height: 60px; max-height: 60px; }}
#menu QPushButton {{ font-weight: 500; padding: 0 22px; }}
#menu QPushButton:hover {{ background: {c['hover']}; }}
#menu QPushButton:checked {{ background: {c['field']}; font-weight: 600; }}
#menu QPushButton:focus {{ padding: 0 19px; }}

QLabel[role="rule"] {{ color: {c['bg']}; font-size: 22px; font-weight: 500; }}

QFrame[role="pills"] {{ background: {c['card']}; border-radius: 28px; }}
QFrame[role="card"] QFrame[role="pills"] {{ background: {c['hover']}; }}
QFrame[role="pills"] QPushButton, QFrame[role="card"] QFrame[role="pills"] QPushButton {{
    min-height: 48px; max-height: 48px; padding: 0 20px; border-radius: 24px;
    background: transparent; font-weight: 500;
}}
QFrame[role="pills"] QPushButton:hover {{ background: {c['hover']}; }}
QFrame[role="pills"] QPushButton:checked,
QFrame[role="card"] QFrame[role="pills"] QPushButton:checked {{
    background: {c['field']}; font-weight: 600;
}}
QFrame[role="pills"] QPushButton:focus {{
    min-height: 42px; max-height: 42px; padding: 0 17px;
}}
QFrame[narrow="true"] QPushButton {{ padding: 0 14px; }}
QFrame[narrow="true"] QPushButton:focus {{ padding: 0 11px; }}

#question {{ background: {c['ink']}; border-radius: 28px; }}
#question QLabel {{ color: {c['bg']}; }}
#question QPushButton[role="danger"] {{
    background: {c['red']}; color: white; border: none; min-height: 52px; max-height: 52px;
    padding: 0 26px;
}}
#question QPushButton:focus {{
    border: 3px solid {c['border']}; min-height: 46px; max-height: 46px; padding: 0 23px;
}}

QSlider {{ min-height: 44px; border: 3px solid transparent; border-radius: 16px; }}
QSlider:focus {{ border: 3px solid {c['focus']}; }}
QSlider::groove:horizontal {{ height: 6px; background: {c['border']}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {c['button']}; border-radius: 3px; }}
QSlider::handle:horizontal {{
    width: 24px; height: 24px; margin: -9px 0; border-radius: 12px; background: {c['button']};
}}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{
    background: {c['border']}; border-radius: 3px; margin: 2px; min-height: 44px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
"""


def glass_style(glass: dict) -> str:
    """Return the extra rules for the pages with the gradient."""
    pale, field, hover, muted = (f"rgba{glass[name]}" for name in
                                 ("pale", "field", "hover", "muted"))
    return f"""
#glass QLabel[role="muted"] {{ color: {muted}; }}
#glass QPushButton[role="round"], #glass #menu, #glass QFrame[role="card"] {{
    background: {pale};
}}
#glass QPushButton[role="round"]:hover {{ background: {hover}; }}
#glass #menu QPushButton {{ background: transparent; }}
#glass #menu QPushButton:checked {{ background: {field}; }}
#glass #form {{ background: {field}; border-radius: 26px; }}
#large QLabel {{ font-size: 18px; }}
#large QLabel[role="muted"] {{ font-size: 17px; }}
#large #message QLabel {{ font-size: 15px; }}
#next {{ background: {field}; border-radius: 32px; }}
#help {{ background: {field}; border-radius: 26px; }}
#bar {{ background: #3E4A2D; border-radius: 28px; min-height: 56px; }}
#bar QLabel {{ color: white; font-weight: 600; }}
"""


def load_fonts() -> None:
    for file in sorted(FONT_FOLDER.glob("*.ttf")):
        if QFontDatabase.addApplicationFont(str(file)) == -1:  # -1 means failure
            raise RuntimeError(f"Cannot load the font {file.name}")


def apply_theme(application: QApplication) -> None:
    """Style the application with the colors in use now."""
    if "Figtree" not in QFontDatabase.families():
        load_fonts()
    application.setStyle("Fusion")  # the same look on every computer
    application.setFont(QFont("Figtree"))
    palette = application.palette()  # colors of what the style sheet does not name
    for role, name in [(QPalette.ColorRole.Window, "bg"), (QPalette.ColorRole.Base, "field"),
                       (QPalette.ColorRole.WindowText, "ink"), (QPalette.ColorRole.Text, "ink"),
                       (QPalette.ColorRole.Button, "card"), (QPalette.ColorRole.ButtonText, "ink"),
                       (QPalette.ColorRole.PlaceholderText, "muted")]:
        palette.setColor(role, QColor(colors[name]))
    application.setPalette(palette)
    application.setStyleSheet(
        style_sheet(colors) + glass_style(GLASS_DARK if is_dark() else GLASS_LIGHT))


def is_dark() -> bool:
    return colors["bg"] == DARK["bg"]


def switch_mode() -> None:
    """Change between light and dark, also in windows that are open."""
    colors.update(LIGHT if is_dark() else DARK)
    application = QApplication.instance()
    apply_theme(application)
    for widget in application.allWidgets():
        # Icons are pictures, so the style sheet cannot color them. Our own
        # widgets with an icon have this function to draw it again.
        if hasattr(widget, "apply_colors"):
            widget.apply_colors()
        widget.update()
