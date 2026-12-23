"""Start the application.  Run:  python -m meddesk"""
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from meddesk.database import create_tables
from meddesk.ui.main_window import MainWindow
from meddesk.ui.theme import IMAGE_FOLDER, apply_theme


def main() -> int:
    create_tables()
    application = QApplication(sys.argv)
    apply_theme(application)
    application.setWindowIcon(QIcon(str(IMAGE_FOLDER / "meddesk_icon.png")))  # also in the Dock
    window = MainWindow()
    window.show()
    return application.exec()


if __name__ == "__main__":
    sys.exit(main())
