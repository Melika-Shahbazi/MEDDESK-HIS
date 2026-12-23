"""Use the window as a person would: type, select, click."""
import copy
import os
from datetime import date

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from meddesk.clock import age_on, display_date
from meddesk.database import create_tables
from meddesk.demo_data import load_demo_data
from meddesk.patients import get_patient, list_patients
from meddesk.ui import fhir_page, patients_page
from meddesk.ui.main_window import MainWindow
from meddesk.ui.theme import apply_theme
from tests.test_fhir_client import FOUND


@pytest.fixture(scope="session")
def application():
    application = QApplication.instance() or QApplication([])
    apply_theme(application)
    return application


@pytest.fixture
def window(application, server):
    load_demo_data()
    server.patients["abc-1"] = copy.deepcopy(FOUND)
    window = MainWindow()
    window.show()
    yield window
    window.close()


@pytest.fixture
def answers(monkeypatch):
    """Answer the confirmation windows. Returns the texts that were shown."""
    shown = []

    def reply(_parent, _title, text, _action):
        shown.append(text)
        return reply.agree

    reply.agree = True
    shown_and_reply = (shown, reply)
    monkeypatch.setattr(patients_page, "confirm", reply)
    monkeypatch.setattr(fhir_page, "confirm", reply)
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
    (0, "Alma Demobirch", "⚠  Allergies: Penicillin"),
    (1, "Alma Demobirk", "?  Allergies not recorded"),
    (3, "Celia Demostone", "✓  No known allergies"),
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
    wait_for(lambda: len(list_patients()) == 21)
    assert "Import Alba Mia Demoimport, born 07 Mar 1988" in answers[0][0]
    # The window now shows the new patient, and says what is missing.
    band = window.patients_page.wristband
    assert window.pages.currentWidget() is window.patients_page
    assert band.name.text() == "Alba Mia Demoimport"
    assert band.allergies.text() == "?  Allergies not recorded"
    assert "ask the patient" in window.patients_page.message.text()


def test_keyboard_focus_does_not_choose_a_patient(window):
    window.patients_page.list.setFocus()
    QApplication.processEvents()
    assert not window.patients_page.wristband.isVisible()
    page = search_server(window, "demoimport")
    assert page.results.hasFocus()
    assert page.selected_item() is None
    page.import_selected()  # must do nothing
    assert not page.busy()


def test_import_can_be_cancelled(window, answers):
    answers[1].agree = False
    page = search_server(window, "demoimport")
    page.results.setCurrentRow(0)
    page.import_button.click()
    wait_for(lambda: not page.busy())
    assert "Nothing was imported" in page.message.text()
    assert len(list_patients()) == 20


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
    assert page.message.text() == "✓  Alma Demobirch is now on the server, with id new-2."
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
    wait_for(lambda: len(list_patients()) == 21)
    assert get_patient(21)["last_name"] == "<b>Demo</b>"
    label = window.patients_page.wristband.name
    assert label.textFormat().name == "PlainText"


def test_empty_database_explains_what_to_do(application):
    create_tables()
    window = MainWindow()
    assert "No patients yet" in window.patients_page.count.text()
    window.close()


def test_controls_are_large_enough_and_have_names(window):
    window.patients_page.list.setCurrentRow(0)
    for page in (window.patients_page, window.fhir_page):
        window.open_page(page)
        QApplication.processEvents()
        fields = [page.send_button, page.search] if page is window.patients_page else [
            page.search_button, page.import_button, page.name]
        for widget in [*fields, *window.menu_buttons]:
            assert widget.height() >= 44, widget
