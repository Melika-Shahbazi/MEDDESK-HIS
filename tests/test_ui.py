"""Use the window as a person would: type, select, click."""
import copy
import os
from contextlib import closing
from datetime import date, time, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen

import pytest
from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtWidgets import QApplication, QPushButton

from meddesk.clock import age_on, clinic_today, display_date, short_day
from meddesk.appointments import add_appointment, list_appointments
from meddesk.database import connect
from meddesk.patients import get_patient, look_alikes, search_patients
from meddesk.ui import edit_dialog, fhir_page, hl7_page, main_window, patients_page, register_page, theme, users_page, workspace
from meddesk.ui.workspace import Workspace
from meddesk.ui.theme import apply_theme
from meddesk.users import log_in
from tests.test_fhir_client import FOUND


@pytest.fixture(scope="session")
def application():
    application = QApplication.instance() or QApplication([])
    apply_theme(application)
    return application


@pytest.fixture
def window(application, server, people):
    """The screens of the reception, after a login."""
    server.patients["abc-1"] = copy.deepcopy(FOUND)
    log_in("reception", people["reception"])
    window = Workspace()
    window.show()
    yield window
    window.wait_for_tasks()
    window.close()


@pytest.fixture
def answers(monkeypatch):
    """Answer the confirmation windows. Returns the texts that were shown."""
    shown = []

    def reply(_parent, _title, text, _action, keep="Cancel", danger=False):
        shown.append(text)
        return reply.agree

    reply.agree = True
    shown_and_reply = (shown, reply)
    for page in (patients_page, fhir_page, register_page, edit_dialog, users_page, main_window,
                 hl7_page, workspace):
        monkeypatch.setattr(page, "confirm", reply)
    return shown_and_reply


def wait_for(condition):
    """Let Qt work until the condition is true, for at most 5 seconds."""
    loop, timer, limit = QEventLoop(), QTimer(), QTimer()
    timer.timeout.connect(lambda: condition() and loop.quit())
    limit.setSingleShot(True)
    limit.timeout.connect(loop.quit)
    timer.start(5)
    limit.start(5000)
    loop.exec()
    timer.stop()
    assert condition(), "Nothing happened within 5 seconds"


def search_server(window, name):
    page = window.fhir_page
    window.open_page(page)
    page.name.setText(name)
    page.search_button.click()
    wait_for(lambda: not page.busy())
    return page


def test_dates_and_ages():
    assert display_date(date(1990, 4, 5)) == "05 Apr 1990"
    assert age_on(date(1990, 4, 5), date(2026, 4, 4)) == 35
    assert age_on(date(1990, 4, 5), date(2026, 4, 5)) == 36
    assert age_on(date(1972, 2, 29), date(2027, 2, 28)) == 54


@pytest.mark.parametrize("row, name, allergies", [
    (0, "Alma Demobirch", "Allergies: Penicillin"),
    (1, "Alma Demobirk", "Allergies not recorded"),
    (3, "Celia Demostone", "No known allergies"),
])
def test_wristband_identifies_the_patient(window, row, name, allergies):
    page = window.patients_page
    page.list.setCurrentRow(row)
    band = page.wristband
    assert band.isVisible()
    assert band.name.plain == name
    assert band.number.plain == f"Patient ID {row + 1}"
    assert "19" in band.birth.plain and "years" in band.birth.plain
    assert band.allergies.text() == allergies


def test_list_search_and_empty_states(window):
    page = window.patients_page
    assert page.list.count() == 20
    assert not page.wristband.isVisible()  # nobody is selected at the start
    page.list.setCurrentRow(0)
    page.search.setText("DEMOBIR")
    assert page.list.count() == 2
    assert page.wristband.name.plain == "Alma Demobirch"  # selection is kept
    page.search.setText("20")
    assert page.list.count() == 1
    page.search.setText("nobody")
    assert "No patient matches" in page.nobody_text.text()
    assert not page.wristband.isVisible()  # never the details of a hidden row


def test_similar_names_are_marked(window):
    page = window.patients_page
    notes = {page.list.item(row).data(Qt.ItemDataRole.UserRole): page.list.item(row).text()
             for row in range(page.list.count())}
    assert {number for number, text in notes.items() if "check ID" in text} == {1, 2}
    page.search.setText("Demobirch")  # also when the search hides the other one
    assert "check ID" in page.list.item(0).text()


@pytest.mark.parametrize("one, two, alike", [
    (("Ann", "Smith"), ("ann", "Smith "), True), (("Ann", "Smith"), ("Ann", "Smyth"), True),
    (("Anna", "Smith"), ("Bella", "Smith"), False), (("Marie", "Dubois"), ("Maria", "Dubois"), True),
    (("John", "Smith"), ("Jon", "Smyth"), True), (("Zoé", "Demo"), ("Zoe", "Demo"), True),
    (("Ann", "Smith"), ("Ann", "Jones"), False), (("Ann", "Smith"), ("Bob", "Smith"), False),
])
def test_rule_for_similar_names(one, two, alike):
    people = [{"patient_id": number, "first_name": name[0], "last_name": name[1]}
              for number, name in enumerate((one, two))]
    assert look_alikes(people) == ({0, 1} if alike else set())


def picture_when_settled(widget):
    for _ in range(5):  # Qt may need a few rounds to place everything
        QApplication.processEvents()
    return widget.grab().toImage()


def test_dark_mode_changes_every_part_and_back(window):
    window.patients_page.list.setCurrentRow(0)
    window.patients_page.edit_button.setFocus()  # not the search: its cursor blinks
    before = picture_when_settled(window)
    theme.switch_mode()
    try:
        dark = picture_when_settled(window)
        assert dark.pixelColor(2, 2).name().upper() == theme.DARK["bg"]
    finally:
        theme.switch_mode()
    assert picture_when_settled(window) == before  # nothing keeps a dark color


def test_nothing_is_cut_in_the_smallest_window(application, people):
    app = main_window.MainWindow()
    log_in("reception", people["reception"])
    app.open_workspace()
    app.show()
    app.resize(app.minimumSize())
    app.workspace.patients_page.list.setCurrentRow(0)
    QApplication.processEvents()
    page = app.workspace.patients_page
    assert app.width() == app.minimumSize().width()
    for item in [*app.workspace.menu_buttons, page.book_button, page.send_button]:
        assert item.width() >= item.sizeHint().width(), item.text()
    assert page.wristband.allergies.isVisible()
    app.close()


@pytest.mark.parametrize("last_name, allergies", [
    ("Demobirch", 14), ("Demo-" * 8 + "Birch", 1), ("Demo-" * 8 + "Birch", 14)])
def test_name_and_allergies_are_never_cut(application, people, last_name, allergies):
    with closing(connect()) as connection, connection:
        connection.execute(
            "UPDATE patient SET last_name = ?, allergy_status = 'recorded', allergies = ?"
            " WHERE patient_id = 1",
            (last_name, "\n".join(f"Invented allergy {n}" for n in range(allergies))))
    app = main_window.MainWindow()
    log_in("reception", people["reception"])
    app.open_workspace()
    app.show()
    app.resize(app.minimumSize())
    app.workspace.patients_page.list.setCurrentRow(0)
    for _ in range(3):
        QApplication.processEvents()
    band = app.workspace.patients_page.wristband
    for label in (band.name, band.allergies.label):
        assert label.height() >= label.heightForWidth(label.width())
        inside = label.parentWidget()
        assert label.geometry().bottom() <= inside.height()
    assert band.name.geometry().bottom() <= band.birth.geometry().top()
    assert band.allergies.geometry().bottom() <= band.height()
    bottom = band.mapTo(app, band.rect().bottomLeft()).y()
    assert bottom < app.height()
    app.close()


def test_search_and_import(window, answers):
    page = search_server(window, "demoimport")
    assert page.results.count() == 1
    assert not page.import_button.isEnabled()  # nothing is chosen for the user
    page.results.setCurrentRow(0)
    page.import_button.click()
    wait_for(lambda: len(search_patients()) == 21)
    assert "Import Alba Mia Demoimport, born 07 Mar 1988" in answers[0][0]
    # The window now shows the new patient, and says what is missing.
    band = window.patients_page.wristband
    assert window.pages.currentWidget() is window.patients_page
    assert band.name.plain == "Alba Mia Demoimport"
    assert band.allergies.text() == "Allergies not recorded"
    assert "ask the patient" in window.patients_page.message.text()


def test_keyboard_focus_does_not_choose_a_patient(window):
    window.patients_page.list.setFocus()
    QApplication.processEvents()
    assert not window.patients_page.wristband.isVisible()
    page = search_server(window, "demoimport")
    assert page.results.hasFocus()
    assert page.results.selected_value() is None
    page.import_selected()  # must do nothing
    assert not page.busy()


def test_import_can_be_cancelled(window, answers):
    answers[1].agree = False
    page = search_server(window, "demoimport")
    page.results.setCurrentRow(0)
    page.import_button.click()
    wait_for(lambda: not page.busy())
    assert "Nothing was imported" in page.message.text()
    assert len(search_patients()) == 20


def test_import_warns_about_the_same_person(window, answers, server):
    server.patients["abc-1"]["name"] = [{"family": "Demobirch", "given": ["Alma"]}]
    server.patients["abc-1"]["birthDate"] = "1990-04-05"
    answers[1].agree = False
    page = search_server(window, "demobirch")
    page.results.setCurrentRow(0)
    page.import_button.click()
    wait_for(lambda: not page.busy())
    assert "already has a patient with this name and birth date (ID 1)" in answers[0][0]


def test_server_problems_and_no_results_are_shown(window, server):
    assert "No patient found" in search_server(window, "zzz").message.text()
    server.next_answer = (503, "")
    page = search_server(window, "demo")
    assert "HTTP 503" in page.message.text()
    assert page.search_button.isEnabled()  # the user can try again


def test_send_names_the_patient_and_saves_the_link(window, answers, server):
    page = window.patients_page
    page.list.setCurrentRow(0)
    page.send_button.click()
    page.list.setCurrentRow(3)  # the user opens another patient meanwhile
    wait_for(lambda: "is now on the server" in page.message.text())
    assert "Send Alma Demobirch, born 05 Apr 1990, ID 1" in answers[0][0]
    assert page.message.text() == "Alma Demobirch is now on the server, with id new-2."
    assert page.wristband.name.plain == "Celia Demostone"
    assert server.patients["new-2"]["name"][0]["family"] == "Demobirch"


def test_cancelled_send_sends_nothing(window, answers, server):
    answers[1].agree = False
    window.patients_page.list.setCurrentRow(0)
    window.patients_page.send_button.click()
    assert server.requests == []


def test_names_are_shown_as_plain_text(window, server, answers):
    server.patients["abc-1"]["name"] = [{"family": "<b>Demo</b>", "given": ["<h1>A</h1>"]}]
    page = search_server(window, "demo")
    page.results.setCurrentRow(0)
    page.import_button.click()
    wait_for(lambda: len(search_patients()) == 21)
    assert get_patient(21)["last_name"] == "<b>Demo</b>"
    label = window.patients_page.wristband.name
    assert "&lt;b&gt;Demo" in label.text()  # shown as text, not used as formatting


def test_empty_database_explains_what_to_do(window):
    with closing(connect()) as connection, connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("DELETE FROM patient")
    window.patients_page.refresh()
    assert "No patients yet" in window.patients_page.nobody_text.text()


def test_controls_are_large_enough_and_have_names(window):
    window.patients_page.list.setCurrentRow(0)
    for page in (window.patients_page, window.fhir_page):
        window.open_page(page)
        QApplication.processEvents()
        fields = [page.send_button, page.search] if page is window.patients_page else [
            page.search_button, page.import_button, page.name]
        for widget in [*fields, *window.menu_buttons]:
            assert widget.height() >= 44, widget


def fill(page, **values):
    """Type values into the form of a page."""
    for name, value in values.items():
        control = getattr(page, "form", page).fields[name].control
        if hasattr(control, "select_value"):
            control.select_value(value)
        elif hasattr(control, "setPlainText"):
            control.setPlainText(value)
        else:
            control.setText(value)


def test_register_a_patient(window):
    page = window.register_page
    window.open_page(page)
    fill(page, first_name="Tara", last_name="Demotest", birth_date="07 03 1988",
         gender="female", phone="+00 9", doctor_id=2, blood_type="O-", notes="Line 1")
    assert "07 Mar 1988, " in page.form.fields["birth_date"].hint.text()
    page.form.fields["allergies"].control.buttons["recorded"].click()
    fill(page, allergy_list="Latex\n\nAspirin")
    page.save()
    patient = get_patient(21)
    assert {key: patient[key] for key in (
        "first_name", "birth_date", "gender", "phone", "doctor_name", "blood_type",
        "notes", "allergies", "email")} == {
        "first_name": "Tara", "birth_date": "1988-03-07", "gender": "female",
        "phone": "+00 9", "doctor_name": "Bruno Demonerve", "blood_type": "O-",
        "notes": "Line 1", "allergies": "Latex\nAspirin", "email": None}
    assert window.pages.currentWidget() is window.patients_page
    assert window.patients_page.wristband.name.plain == "Tara Demotest"
    # The next patient starts with an empty form.
    assert page.form.fields["first_name"].control.text() == ""
    assert page.form.fields["allergies"].control.value() == "not_recorded"


def test_registration_errors_are_next_to_the_fields(window):
    page = window.register_page
    window.open_page(page)
    fill(page, first_name="Tara", birth_date="31 02 1988")
    page.form.fields["allergies"].control.buttons["recorded"].click()
    QApplication.processEvents()  # let Qt activate the window
    page.save()
    shown = {name for name, field in page.form.fields.items() if field.error.isVisible()}
    assert shown == {"last_name", "birth_date", "gender", "allergy_list"}
    assert "4 fields" in page.message.text()
    assert page.form.fields["last_name"].control.hasFocus()  # the first wrong field
    assert page.form.fields["first_name"].control.text() == "Tara"  # nothing is lost
    assert len(search_patients()) == 20


def test_hidden_allergy_list_is_not_saved(window):
    page = window.register_page
    fill(page, first_name="Tara", last_name="Demotest", birth_date="07 03 1988", gender="female",
         allergy_list="Latex")
    page.form.fields["allergies"].control.buttons["none_known"].click()
    page.save()
    assert (get_patient(21)["allergy_status"], get_patient(21)["allergies"]) == ("none_known", None)


def test_registering_the_same_person_needs_a_confirmation(window, answers):
    answers[1].agree = False
    page = window.register_page
    fill(page, first_name="alma", last_name="DEMOBIRCH", birth_date="05 04 1990", gender="female")
    page.save()
    assert "(ID 1)" in answers[0][0]
    assert len(search_patients()) == 20


@pytest.fixture
def booking(window):
    window.patients_page.list.setCurrentRow(0)
    window.patients_page.book_button.click()
    assert window.pages.currentWidget() is window.booking_page
    return window.booking_page


def next_monday():
    """A working day in the future with no demo appointments."""
    day = max(clinic_today(), date(2027, 2, 1)) + timedelta(days=7)
    return day - timedelta(days=day.weekday())


def choose(page, doctor_id, kind, day, at):
    next(b for b in page.doctor_group.buttons() if b.doctor["doctor_id"] == doctor_id).click()
    page.kind.buttons[kind].click()
    page.date.setText(f"{day:%d %m %Y}")
    time_button(page, at).click()


def time_button(page, at):
    return next(b for b in page.time_group.buttons() if b.text().startswith(at))


def test_book_and_taken_times(window, booking):
    day = next_monday()
    before = len(list_appointments(1))
    assert not booking.book_button.isEnabled()
    choose(booking, 1, "Consultation", day, "09:00")
    assert [label.text() for label in booking.lines][2:] == [
        short_day(day), "at 09:00", "Consultation, 30 minutes"]
    booking.reason.control.setPlainText("Check")
    booking.book_button.click()
    saved = [a for a in list_appointments(1) if a["start_at"].startswith(day.isoformat())]
    assert len(saved) == 1 and len(list_appointments(1)) == before + 1
    assert (saved[0]["reason"], saved[0]["end_at"][11:16]) == ("Check", "09:30")
    # Back at the patient, with a message that names them
    assert window.pages.currentWidget() is window.patients_page
    assert window.booking_page is None
    assert "Booked for Alma Demobirch: Monday" in window.patients_page.message.text()

    # The same doctor and time for another patient
    window.patients_page.list.setCurrentRow(1)
    window.patients_page.book_button.click()
    other = window.booking_page
    choose(other, 1, "Consultation", day, "10:00")
    taken = [b.text() for b in other.time_group.buttons() if not b.isEnabled()]
    assert taken == ["08:45 taken", "09:00 taken", "09:15 taken"]  # 08:45 would last until 09:15
    other.minutes.buttons[15].click()
    assert other.start is None  # another length: choose the time again
    assert time_button(other, "08:45").isEnabled()

    # Somebody else books the same time while this page is open.
    time_button(other, "11:00").click()
    add_appointment(3, 1, day, time(11), 15, "Follow-up")
    other.book_button.click()
    assert "busy from 11:00 to 11:15" in other.message.text()
    assert other.start is None and not time_button(other, "11:00").isEnabled()


def test_booking_needs_everything_and_no_past_day(booking):
    texts = []
    for button in (booking.kind.buttons["Follow-up"], None):
        texts.append(booking.missing.text())
        if button:
            button.click()
    assert texts == ["Choose what it is for.", "Choose a day."]  # the doctor is known
    booking.date.setText("01 01 2020")
    assert "in the past" in booking.date_error.text() and booking.day is None
    booking.choose_day(next_monday())
    time_button(booking, "09:00").click()
    assert booking.book_button.isEnabled()
    booking.move_week(7)  # another week: choose the day and time again
    assert booking.day is None and not booking.book_button.isEnabled()
    while booking.before.isEnabled():
        booking.move_week(-7)
    past = [b.isEnabled() for b in booking.day_buttons]
    assert past == [n >= clinic_today().weekday() for n in range(7)]


def test_leaving_a_booking_asks_only_when_text_is_lost(window, booking, answers):
    booking.reason.control.setPlainText("Pain")
    answers[1].agree = False
    window.menu_buttons[1].click()
    assert window.pages.currentWidget() is booking and window.unsaved()
    assert window.menu_buttons[0].isChecked()
    assert "Alma Demobirch" in answers[0][0]
    answers[1].agree = True
    window.menu_buttons[1].click()
    assert window.pages.currentWidget() is window.register_page and window.booking_page is None


def test_register_button_works_when_the_form_is_complete(window):
    page = window.register_page
    window.open_page(page)
    assert not page.save_button.isEnabled() and page.reason.text() == "Enter the first name."
    fill(page, first_name="Alma", birth_date="31 02 1988")
    page.form.fields["birth_date"].control.editingFinished.emit()  # the user leaves the field
    assert page.form.fields["birth_date"].error.isVisible()
    fill(page, birth_date="07 03 1988")
    assert not page.form.fields["birth_date"].error.isVisible()
    assert page.card.values["Name"].text() == "Alma [last name]"
    fill(page, last_name="Demobirch")
    page.form.fields["gender"].control.buttons["female"].click()
    assert page.save_button.isEnabled() and not page.reason.isVisible()
    assert page.card.values["Allergies"].text() == "Allergies not recorded"
    text = page.similar.text()
    assert "Alma Demobirch (ID 1)" in text and "Alma Demobirk (ID 2)" in text
    fill(page, last_name="Demotest")
    assert not page.similar.isVisible()


def test_cancel_an_appointment(window, answers):
    page = window.patients_page
    patient_id = next(p["patient_id"] for p in search_patients() if any(
        a["status"] == "booked" for a in list_appointments(p["patient_id"])))
    page.show_patient(patient_id, "")
    QApplication.processEvents()  # Qt shows new rows a moment later
    buttons = [b for b in page.appointments_area.findChildren(QPushButton) if b.isVisible()]
    open_before = [a for a in list_appointments(patient_id) if a["status"] in ("booked", "pending")]
    assert len(buttons) == len(open_before)
    buttons[0].click()
    changed = [a for a in list_appointments(patient_id)
               if a["appointment_id"] == open_before[0]["appointment_id"]][0]
    assert changed["status"] == "cancelled"
    assert page.wristband.name.plain in answers[0][0]
    assert "Cancelled for" in page.message.text()


def test_save_pdf_names_the_patient(window, answers, monkeypatch, temporary_data_folder):
    opened = []
    monkeypatch.setattr(patients_page.QDesktopServices, "openUrl", opened.append)
    window.patients_page.list.setCurrentRow(0)
    window.patients_page.pdf_button.click()
    assert "Alma Demobirch, ID 1" in answers[0][0]
    path = temporary_data_folder.resolve() / "pdf" / "patient-1.pdf"
    assert path.exists() and [url.toLocalFile() for url in opened] == [str(path)]


def test_mouse_wheel_does_not_change_a_choice(window):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    control = window.register_page.form.fields["blood_type"].control
    control.select_value("O-")
    event = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(), QPoint(0, -120),
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                        Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(control, event)
    assert control.currentData() == "O-"
