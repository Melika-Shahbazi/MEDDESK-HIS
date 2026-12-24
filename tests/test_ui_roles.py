"""Login, automatic lock, and what each role sees in the window."""
from contextlib import closing
from datetime import date

import pytest
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from meddesk.access import COMMAND_LINE, audit_entries, current_user, start_session
from meddesk.database import connect
from meddesk.notes import list_notes
from meddesk.patients import get_patient, search_patients
from meddesk.ui import main_window, patients_page, theme, users_page
from meddesk.ui.cards import DepartmentPicture
from meddesk.ui.edit_dialog import EditDialog
from meddesk.ui.main_window import MainWindow
from meddesk.ui.widgets import AllergyBanner, Question
from tests.test_ui import answers, application, fill, window  # noqa: F401  (fixtures)


@pytest.fixture
def app(application, people):
    app = MainWindow()
    app.show()
    yield app
    if app.workspace is not None and app.workspace.patients_page is not None:
        app.workspace.patients_page.drafts.clear()
        if app.workspace.patients_page.note is not None:
            app.workspace.patients_page.note.control.clear()
    app.close()


def log_in_as(app, people, username):
    app.login_page.name.control.setText(username)
    app.login_page.password.control.setText(people[username])
    app.login_page.submit()
    return app.workspace


def shown_text(widget) -> str:
    QApplication.processEvents()
    return "\n".join(getattr(label, "plain", label.text()) for label in widget.findChildren(QLabel) if label.isVisible())


@pytest.mark.parametrize("username, titles", [
    ("reception", ["Patients", "Register patient", "FHIR server", "HL7"]),
    ("ada", ["My patients"]),
    ("alma", ["My appointments"]),
    ("admin", ["Users", "Audit log"]),
])
def test_navigation_has_only_what_the_role_can_do(app, people, username, titles):
    workspace = log_in_as(app, people, username)
    assert [item.text() for item in workspace.menu_buttons] == titles
    for item in workspace.menu_buttons:
        item.click()  # every page opens without an error


def test_wrong_password_is_explained_and_removed(app):
    app.login_page.name.control.setText("ada")
    app.login_page.password.control.setText("wrong")
    app.login_page.submit()
    assert app.login_page.message.text() == "Wrong username or password."
    assert app.login_page.password.control.text() == ""
    assert app.workspace is None


def test_first_start_says_how_to_create_accounts(application, database):
    app = MainWindow()
    assert "python -m meddesk.demo_users" in app.login_page.message.text()
    app.close()


def test_log_out_removes_everything_of_the_user(app, people):
    log_in_as(app, people, "reception").patients_page.list.setCurrentRow(0)
    app.ask_to_log_out()
    assert app.workspace is None and current_user() is None
    assert app.stack.count() == 2
    assert app.login_page.name.control.text() == ""


@pytest.fixture
def clock(monkeypatch):
    now = [1_800_000_000.0]
    monkeypatch.setattr(main_window.time, "time", lambda: now[0])
    return now


def press_a_key(widget):
    QApplication.sendEvent(widget, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_A,
                                             Qt.KeyboardModifier.NoModifier, "a"))


def test_lock_after_five_minutes_without_activity(app, people, clock):
    workspace = log_in_as(app, people, "reception")
    workspace.patients_page.list.setCurrentRow(0)
    clock[0] += 299
    press_a_key(workspace.patients_page.search)  # still working
    clock[0] += 299
    app.lock_if_idle()
    assert app.is_open()
    clock[0] += 2
    app.lock_if_idle()
    assert not app.is_open()
    assert "Alma" not in shown_text(app)

    app.lock_page.password.control.setText("wrong")
    app.lock_page.submit()
    assert not app.is_open()
    app.lock_page.password.control.setText(people["reception"])
    app.lock_page.submit()
    assert app.is_open()
    assert workspace.patients_page.wristband.name.plain == "Alma Demobirch"


def test_first_key_after_sleep_locks_and_is_not_typed(app, people, clock):
    workspace = log_in_as(app, people, "reception")
    clock[0] += 3600
    press_a_key(workspace.patients_page.search)
    assert not app.is_open()
    assert workspace.patients_page.search.text() == ""


def test_lock_closes_a_window_with_a_patient(app, people):
    workspace = log_in_as(app, people, "reception")
    dialog = EditDialog(workspace.patients_page, get_patient(1))
    dialog.show()
    app.lock()
    assert not dialog.isVisible()
    # A question that comes up behind the lock screen is not asked: it means no.
    assert patients_page.confirm(workspace.patients_page, "T", "Alma Demobirch?", "Yes") is False


def test_doctor_writes_a_note(app, people, answers):
    page = log_in_as(app, people, "ada").patients_page
    for hidden in (page.book_button, page.edit_button, page.send_button):
        assert hidden.isHidden()
    page.list.setCurrentRow(0)
    name = page.wristband.name.plain
    number = page.patient["patient_id"]
    page.save_note()
    assert "Write the note first" in page.note.error.text()
    page.note.control.setPlainText("Stable.")
    page.note_button.click()
    assert name in answers[0][-1] and f"ID {number}" in answers[0][-1]
    assert [note["text"] for note in list_notes(number)] == ["Stable."]
    assert page.note.control.toPlainText() == ""


def test_draft_note_stays_with_its_patient(app, people, answers):
    page = log_in_as(app, people, "ada").patients_page
    page.list.setCurrentRow(0)
    page.note.control.setPlainText("About the first patient")
    page.list.setCurrentRow(1)
    assert page.note.control.toPlainText() == ""
    page.list.setCurrentRow(0)
    assert page.note.control.toPlainText() == "About the first patient"
    page.list.setCurrentRow(1)
    answers[1].agree = False
    app.ask_to_log_out()  # asks first, because of the draft
    assert "not saved" in answers[0][-1] and app.workspace is not None
    answers[1].agree = True


def test_patient_page_shows_no_other_person_and_no_buttons(app, people):
    workspace = log_in_as(app, people, "alma")
    page = workspace.pages.currentWidget()
    text = shown_text(page)
    assert "Alma Demobirch" in text and "Your next appointment" in text
    assert "Demobirk" not in text
    assert [b for b in page.findChildren(QPushButton) if b.isVisible()] == []


def test_admin_adds_disables_and_resets(app, people, answers, monkeypatch):
    passwords = []
    monkeypatch.setattr(users_page, "show_password", lambda _p, name, word: passwords.append((name, word)))
    page = log_in_as(app, people, "admin").pages.widget(0)
    dialog = users_page.AddUserDialog(page)
    dialog.show()
    fill(dialog, role="patient", full_name="Basil Demoriver", username="basil",
         patient_id="3", birth_date="24 11 1958")
    dialog.save()
    assert "No patient has this ID and this birth date" in dialog.message.text()
    fill(dialog, birth_date="23 11 1958")
    dialog.save()
    assert dialog.password

    page.refresh()
    assert page.table.rowCount() == 5
    page.role.buttons["patient"].click()
    assert [page.table.item(row, 1).text() for row in range(2)] == ["alma", "basil"]
    page.role.buttons[None].click()
    button = next(b for b in page.findChildren(QPushButton)
                  if b.accessibleName() == "Disable Rita Demodesk")
    button.click()
    assert "Disable the account of Rita Demodesk (reception)?" in answers[0][-1]
    assert "disabled" in page.message.text()
    page.reset({"user_id": 1, "full_name": "Rita Demodesk", "username": "reception"})
    assert passwords[0][0] == "reception" and passwords[0][1] != people["reception"]


def test_audit_page_filters(app, people):
    log_in_as(app, people, "reception").patients_page.list.setCurrentRow(2)
    app.ask_to_log_out()
    workspace = log_in_as(app, people, "admin")
    workspace.menu_buttons[1].click()
    page = workspace.pages.currentWidget()
    page.patient.control.setText("3")
    rows = [[page.table.item(row, column).text() for column in range(1, 4)]
            for row in range(page.table.rowCount())]
    assert rows == [["Rita Demodesk", "Opened patient", "3"]]
    page.patient.control.setText("")
    page.show_only.buttons[True].click()
    assert page.table.rowCount() == 0
    with pytest.raises(ValueError):
        get_patient(1)  # an admin may not read patients: this is written down
    page.refresh()
    assert [page.table.item(0, column).text() for column in range(1, 4)] == [
        "Max Demoadmin", "Access refused", "1"]
    page.show_only.buttons[False].click()
    assert page.table.rowCount() > 1
    page.patient.control.setText("x")
    assert "whole number" in page.count.text()


def test_edit_shows_before_and_after(window, answers):  # noqa: F811
    dialog = EditDialog(window.patients_page, get_patient(2))
    dialog.show()
    dialog.save()
    assert dialog.message.text() == "Nothing was changed."  # loading loses nothing
    dialog.form.fields["allergies"].control.buttons["recorded"].click()
    fill(dialog, allergy_list="Latex", phone="+00 9")
    answers[1].agree = False
    dialog.save()
    assert get_patient(2)["allergy_status"] == "not_recorded"
    answers[1].agree = True
    dialog.save()
    text = answers[0][-1]
    assert "Change the record of Alma Demobirk, ID 2?" in text
    assert "Phone: +00 000 00 00 02  →  +00 9" in text
    assert "Allergy status: Allergies not recorded  →  Allergies recorded" in text
    assert "Allergies: nothing  →  Latex" in text
    assert get_patient(2)["allergies"] == "Latex"


def test_every_demo_patient_can_be_opened_for_editing_without_a_change(window):  # noqa: F811
    for person in search_patients():
        dialog = EditDialog(window.patients_page, get_patient(person["patient_id"]))
        dialog.save()
        assert dialog.message.text() == "Nothing was changed."


def test_closing_the_window_ends_the_session(app, people):
    log_in_as(app, people, "reception")
    app.close()
    assert current_user() is None
    start_session(COMMAND_LINE)
    assert audit_entries()[0]["action"] == "Logged out"


@pytest.mark.parametrize("username", ["reception", "ada", "alma", "admin"])
def test_keyboard_focus_is_visible_and_goes_where_the_work_starts(app, people, username):
    app.activateWindow()
    workspace = log_in_as(app, people, username)
    QApplication.processEvents()
    start = (workspace.patients_page.search if workspace.patients_page
             else workspace.menu_buttons[0])
    assert start.hasFocus()
    app.lock()
    QApplication.processEvents()
    assert app.lock_page.password.control.hasFocus()
    if workspace.patients_page:
        app.lock_page.password.control.setText(people[username])
        app.lock_page.submit()
        workspace.patients_page.list.setCurrentRow(0)
        page = workspace.patients_page
        tabs = page.tabs.pills.buttons[0] if page.tabs else page.edit_button
        tabs.setFocus()
        QApplication.processEvents()
        assert tabs.hasFocus()
        picture = tabs.grab().toImage()
        colors = {picture.pixelColor(x, y).name().upper()
                  for x in range(picture.width()) for y in range(picture.height())}
        assert theme.colors["focus"] in colors


def test_no_part_of_a_page_opens_as_its_own_window(application, people):
    opened = []

    class Watch(QObject):
        def eventFilter(self, widget, event):
            if event.type() == QEvent.Type.Show and widget.isWidgetType() and widget.isWindow():
                opened.append(type(widget).__name__)
            return False

    watch = Watch()
    application.installEventFilter(watch)
    app = MainWindow()
    app.show()
    for username in people:
        workspace = log_in_as(app, people, username)
        if workspace.patients_page:
            for row in range(workspace.patients_page.list.count()):
                workspace.patients_page.list.setCurrentRow(row)
        app.end_workspace()
    application.removeEventFilter(watch)
    app.close()
    assert opened == ["MainWindow"]


LONG_NAME = "Demo-" * 8 + "Birch"


@pytest.fixture
def long_record(people):
    """Patient 1 with a very long name and fourteen allergies."""
    with closing(connect()) as connection, connection:
        connection.execute(
            "UPDATE patient SET last_name = ?, allergy_status = 'recorded', allergies = ?"
            " WHERE patient_id = 1",
            (LONG_NAME, "\n".join(f"Invented allergy {n}" for n in range(14))))


@pytest.mark.parametrize("username", ["reception", "alma"])
def test_long_record_is_complete_in_the_smallest_window(app, people, long_record, username):
    """While booking, and on the patient's own page."""
    workspace = log_in_as(app, people, username)
    if username == "reception":
        workspace.open_booking(get_patient(1))
    app.resize(app.minimumSize())
    for _ in range(5):
        QApplication.processEvents()
    assert app.height() == app.minimumHeight()
    banner = next(b for b in app.workspace.pages.currentWidget().findChildren(AllergyBanner))
    label = banner.label
    assert label.height() >= label.heightForWidth(label.width())
    assert "allergy 13" in label.text()
    bottom = banner.mapTo(app, banner.rect().bottomLeft()).y()
    assert bottom < app.height()
    if username == "reception":
        button = workspace.booking_page.book_button
        assert button.mapTo(app, button.rect().bottomLeft()).y() < app.height()


@pytest.mark.parametrize("department", ["Cardiology", "Orthopedics", "General Practice",
                                        "Neurology"])
def test_every_department_has_a_picture_or_an_icon(application, department):
    picture = DepartmentPicture(department)
    picture.resize(364, 450)
    image = picture.grab().toImage()
    seen = {image.pixelColor(x, 225).name() for x in range(364)}
    assert len(seen) > 5  # more than the two circles
    assert (picture.image is None) == (department == "Neurology")


def test_question_does_nothing_by_accident(app, people):
    page = log_in_as(app, people, "reception").patients_page
    question = Question(page, "Send", "Send Alma?\n\nEveryone can read it.", "Send Alma",
                        "Cancel", False)
    question.show()
    QApplication.processEvents()
    assert question.keep.hasFocus() and question.keep.isDefault()
    assert [label.text() for label in question.labels] == ["Send Alma?", "Everyone can read it."]
    app.lock()  # the same as Cancel
    assert not question.isVisible() and question.result() == question.DialogCode.Rejected


def test_patient_without_appointments(app, people):
    with closing(connect()) as connection, connection:
        connection.execute("DELETE FROM appointment WHERE patient_id = 1")
    text = shown_text(log_in_as(app, people, "alma").pages.currentWidget())
    assert "You have no appointments coming up." in text and "Nothing yet." in text


def test_doctor_gets_the_similar_name_warning_without_the_other_patient(app, people):
    page = log_in_as(app, people, "ada").patients_page
    rows = [page.list.item(row) for row in range(page.list.count())]
    marked = [row for row in rows if "check ID" in row.text()]
    assert [row.data(Qt.ItemDataRole.UserRole) for row in marked] == [2]
    page.list.setCurrentItem(marked[0])
    everything = shown_text(app) + "".join(row.text() + row.toolTip() for row in rows)
    assert "Demobirk" in everything
    assert "Demobirch" not in everything  # patient 1, of another doctor
    assert 1 not in [row.data(Qt.ItemDataRole.UserRole) for row in rows]
