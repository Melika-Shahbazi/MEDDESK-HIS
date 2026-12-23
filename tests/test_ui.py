"""Use the window as a person would: type, select, click."""
import copy
import os
from contextlib import closing
from datetime import date, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QPushButton

from meddesk.clock import age_on, clinic_today, display_date
from meddesk.appointments import list_appointments
from meddesk.database import connect
from meddesk.patients import get_patient, search_patients
from meddesk.ui import booking_dialog, edit_dialog, fhir_page, hl7_page, main_window, patients_page, register_page, users_page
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

    def reply(_parent, _title, text, _action, keep="Cancel"):
        shown.append(text)
        return reply.agree

    reply.agree = True
    shown_and_reply = (shown, reply)
    for page in (patients_page, fhir_page, register_page, edit_dialog, users_page, main_window,
                 hl7_page):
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
    assert band.name.text() == name
    assert band.number.text() == f"Patient ID {row + 1}"
    assert "19" in band.birth.text() and "years" in band.birth.text()
    assert band.allergies.text() == allergies


def test_list_search_and_empty_states(window):
    page = window.patients_page
    assert page.list.count() == 20
    assert not page.wristband.isVisible()  # nobody is selected at the start
    page.list.setCurrentRow(0)
    page.search.setText("DEMOBIR")
    assert page.list.count() == 2
    assert page.wristband.name.text() == "Alma Demobirch"  # selection is kept
    page.search.setText("20")
    assert page.list.count() == 1
    page.search.setText("nobody")
    assert "No patient matches" in page.count.text()
    assert not page.wristband.isVisible()  # never the details of a hidden row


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
    assert band.name.text() == "Alba Mia Demoimport"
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
    assert page.wristband.name.text() == "Celia Demostone"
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
    assert label.textFormat().name == "PlainText"


def test_empty_database_explains_what_to_do(window):
    with closing(connect()) as connection, connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("DELETE FROM patient")
    window.patients_page.refresh()
    assert "No patients yet" in window.patients_page.count.text()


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
    assert window.patients_page.wristband.name.text() == "Tara Demotest"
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
    dialog = booking_dialog.BookingDialog(window.patients_page, window.patients_page.patient)
    dialog.show()
    yield dialog
    dialog.close()


def next_monday():
    """A working day in the future with no demo appointments."""
    day = max(clinic_today(), date(2027, 2, 1)) + timedelta(days=7)
    return day - timedelta(days=day.weekday())


def test_book_and_double_booking(window, booking):
    day = next_monday()
    before = len(list_appointments(1))
    values = {"doctor": 1, "type": "Consultation", "day": f"{day:%d %m %Y}", "start": "09:00",
              "reason": "Check"}
    fill(booking, **values)
    assert booking.fields["day"].hint.text().startswith("Monday ")
    booking.save()
    assert booking.result() == booking.DialogCode.Accepted
    saved = [a for a in list_appointments(1) if a["start_at"].startswith(day.isoformat())]
    assert len(saved) == 1 and len(list_appointments(1)) == before + 1
    assert (saved[0]["reason"], saved[0]["end_at"][11:16]) == ("Check", "09:30")

    # The same doctor and time for another patient
    other = booking_dialog.BookingDialog(window.patients_page, get_patient(2))
    other.show()
    fill(other, **values)
    other.save()
    assert other.isVisible()
    assert "busy from 09:00 to 09:30" in other.fields["start"].error.text()
    other.close()


def test_booking_errors(booking):
    fill(booking, doctor=None, day="01 01 2020")
    booking.save()
    shown = {name for name, field in booking.fields.items() if field.error.isVisible()}
    assert shown == {"doctor", "type", "day", "start"}
    assert "in the past" in booking.fields["day"].error.text()


def test_cancel_an_appointment(window, answers):
    page = window.patients_page
    patient_id = next(p["patient_id"] for p in search_patients() if any(
        a["status"] == "booked" for a in list_appointments(p["patient_id"])))
    page.show_patient(patient_id, "")
    page.tabs.setCurrentWidget(page.appointments_tab)
    QApplication.processEvents()  # Qt shows new rows a moment later
    buttons = [b for b in page.appointments_tab.findChildren(QPushButton) if b.isVisible()]
    open_before = [a for a in list_appointments(patient_id) if a["status"] in ("booked", "pending")]
    assert len(buttons) == len(open_before)
    buttons[0].click()
    changed = [a for a in list_appointments(patient_id)
               if a["appointment_id"] == open_before[0]["appointment_id"]][0]
    assert changed["status"] == "cancelled"
    assert page.wristband.name.text() in answers[0][0]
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
    control = window.register_page.form.fields["gender"].control
    control.select_value("female")
    event = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(), QPoint(0, -120),
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                        Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(control, event)
    assert control.currentData() == "female"
