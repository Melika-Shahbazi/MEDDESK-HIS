"""Start the application.  Run:  python -m meddesk"""
import sys

from PySide6.QtWidgets import QApplication

from meddesk.database import create_tables
from meddesk.ui.main_window import MainWindow
from meddesk.ui.theme import apply_theme


def main() -> int:
    create_tables()
    application = QApplication(sys.argv)
    apply_theme(application)
    window = MainWindow()
    window.show()
    return application.exec()


if __name__ == "__main__":
    sys.exit(main())
