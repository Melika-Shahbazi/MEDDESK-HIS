"""Admin: the accounts. An admin cannot open patient records."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLineEdit,
                               QMessageBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from meddesk.access import current_user
from meddesk.doctors import list_doctors
from meddesk.ui.form import Choice, DateField, Field, show_errors
from meddesk.ui.widgets import Message, button, confirm, status, text_label
from meddesk.users import ROLES, add_user, list_users, reset_password, set_active, user_errors


def data_table(name: str, headings: list[str], stretch: list[int]) -> QTableWidget:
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
    table.verticalHeader().setDefaultSectionSize(76)
    header = table.horizontalHeader()
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    header.setHighlightSections(False)
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    for column in stretch:
        header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
    return table


def show_password(parent, username: str, password: str) -> None:
    """Show a new password. It cannot be shown again."""
    box = QMessageBox(parent)
    box.setWindowTitle("New password")
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(f"Username: {username}\nPassword: {password}\n\n"
                "Give it to this person only. It is shown once.")
    box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                | Qt.TextInteractionFlag.TextSelectableByKeyboard)
    box.addButton("I wrote it down", QMessageBox.ButtonRole.AcceptRole)
    box.exec()


class AddUserDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Add a user")
        self.setMinimumWidth(480)
        self.password = ""
        doctors = [(f"{doctor['name']}, {doctor['department']}", doctor["doctor_id"])
                   for doctor in list_doctors()]
        self.fields = {
            "role": Field("Role", Choice([(text, role) for role, text in ROLES.items()],
                                         first="Choose"), required=True),
            "full_name": Field("Full name", QLineEdit(), required=True),
            "username": Field("Username", QLineEdit(), "3 to 30 letters or digits", required=True),
            "doctor_id": Field("Doctor", Choice(doctors, first="Choose"), required=True),
            "patient_id": Field("Patient ID", QLineEdit(), required=True),
            "birth_date": DateField("Birth date of the patient"),
        }
        self.fields["role"].control.currentIndexChanged.connect(lambda _index: self.show_fields())
        self.message = Message()
        buttons = QHBoxLayout()
        buttons.addWidget(button("Add user", self.save, primary=True))
        buttons.addWidget(button("Cancel", self.reject))
        buttons.addStretch()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(text_label("Add a user", "title"))
        layout.addWidget(self.message)
        for field in self.fields.values():
            layout.addWidget(field)
        layout.addStretch()
        layout.addLayout(buttons)
        self.show_fields()

    def show_fields(self) -> None:
        """Ask only what the chosen role needs."""
        role = self.fields["role"].control.currentData()
        self.fields["doctor_id"].setVisible(role == "doctor")
        for name in ("patient_id", "birth_date"):
            self.fields[name].setVisible(role == "patient")

    def save(self) -> None:
        number = self.fields["patient_id"].control.text().strip()
        data = {
            "role": self.fields["role"].control.currentData(),
            "full_name": self.fields["full_name"].control.text(),
            "username": self.fields["username"].control.text(),
            "doctor_id": self.fields["doctor_id"].control.currentData(),
            "patient_id": int(number) if number.isdecimal() and len(number) < 10 else None,
            "birth_date": self.fields["birth_date"].value(),
        }
        errors = user_errors(data)
        show_errors(self.fields, errors)
        if errors:
            self.message.show_text("alert", "Not saved. Correct what is marked below.")
            return
        try:
            self.password = add_user(data)
        except ValueError as error:
            self.message.show_text("alert", f"Not saved. {error}")
            return
        self.accept()


class UsersPage(QWidget):
    def __init__(self):
        super().__init__()
        self.message = Message()
        self.table = data_table("Users", ["Name", "Username", "Role", "Status", "Access", "Password"],
                                stretch=[0, 1, 2])
        # Qt does not measure the buttons inside cells, so these widths are fixed.
        for column, width in ((3, 150), (4, 140), (5, 200)):
            self.table.horizontalHeader().setSectionResizeMode(
                column, QHeaderView.ResizeMode.Fixed)
            self.table.setColumnWidth(column, width)
        top = QHBoxLayout()
        top.addWidget(text_label("Users", "title"), 1)
        top.addWidget(button("Add user", self.add, primary=True, picture="add_person"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addWidget(text_label("Admins manage accounts. They cannot open patient records.",
                                    "muted"))
        layout.addWidget(self.message)
        layout.addWidget(self.table, 1)
        for column in (3, 4, 5):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
        self.refresh()

    def refresh(self) -> None:
        users = list_users()
        self.table.setRowCount(0)  # also removes the old buttons
        self.table.setRowCount(len(users))
        for row, user in enumerate(users):
            role = ROLES[user["role"]]
            if user["patient_id"] is not None:
                role += f", ID {user['patient_id']}"
            for column, text in enumerate((user["full_name"], user["username"], role)):
                self.table.setItem(row, column, QTableWidgetItem(text))
            self.set_cell(row, 3, status("ok", "Active") if user["active"]
                          else status("off", "Disabled"))
            if user["user_id"] == current_user()["user_id"]:
                self.set_cell(row, 4, text_label("This is you", "muted"))
            else:
                word = "Disable" if user["active"] else "Enable"
                switch = button(word, lambda u=user: self.switch(u), danger=bool(user["active"]))
                switch.setAccessibleName(f"{word} {user['full_name']}")
                self.set_cell(row, 4, switch)
            reset = button("New password", lambda u=user: self.reset(u), picture="users_key")
            reset.setAccessibleName(f"New password for {user['full_name']}")
            self.set_cell(row, 5, reset)
        for column in (3, 4, 5):  # Qt does not look at widgets when it sizes a column
            self.table.setColumnWidth(column, max(
                self.table.cellWidget(row, column).sizeHint().width()
                for row in range(len(users))))

    def set_cell(self, row: int, column: int, widget: QWidget) -> None:
        """Put a widget in a cell. The style sheet adds the space beside it."""
        widget.ensurePolished()  # Qt must know the style before it measures the text
        widget.setMinimumWidth(widget.sizeHint().width())
        cell = QWidget()
        layout = QHBoxLayout(cell)
        layout.setContentsMargins(0, 6, 0, 6)
        layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        layout.addSpacing(28)  # the style sheet takes this from the width of the cell
        self.table.setCellWidget(row, column, cell)

    def add(self) -> None:
        dialog = AddUserDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            username = dialog.fields["username"].control.text().strip()
            self.message.show_text("ok", f"The account {username} was created.")
            show_password(self, username, dialog.password)

    def switch(self, user: dict) -> None:
        """Disable or enable an account, after a confirmation."""
        word = "Disable" if user["active"] else "Enable"
        if not confirm(self, f"{word} account",
                       f"{word} the account of {user['full_name']} ({user['username']})?",
                       f"{word} {user['full_name']}"):
            return
        try:
            set_active(user["user_id"], not user["active"])
        except ValueError as error:
            self.message.show_text("alert", str(error))
            return
        self.refresh()
        self.message.show_text("ok", f"The account of {user['full_name']} is now "
                               f"{'disabled' if user['active'] else 'active'}.")

    def reset(self, user: dict) -> None:
        """Give an account a new password, after a confirmation."""
        if not confirm(self, "New password",
                       f"Give {user['full_name']} ({user['username']}) a new password? "
                       "The old one stops working.", f"New password for {user['full_name']}"):
            return
        try:
            password = reset_password(user["user_id"])
        except ValueError as error:
            self.message.show_text("alert", str(error))
            return
        self.message.show_text("ok", f"{user['full_name']} has a new password.")
        show_password(self, user["username"], password)
