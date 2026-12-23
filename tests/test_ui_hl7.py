"""The HL7 page, used as the reception would."""
from PySide6.QtWidgets import QApplication, QLabel, QPlainTextEdit

from meddesk.config import hl7_port
from meddesk.demo_hl7 import demo_messages
from meddesk.hl7_network import Receiver, send
from meddesk.patients import get_patient, search_patients
from tests.test_ui import answers, application, wait_for, window  # noqa: F401  (fixtures)

NEW, UPDATE, APPOINTMENT, NO_ID, _ = [text for _, text in demo_messages(4)]


def open_page(window):
    page = window.hl7_page
    window.open_page(page)
    page.receiver_button.click()
    assert page.receiver_status.isVisible()
    assert "Receiving on this computer" in page.receiver_status.text()
    return page


def arrive(page, text):
    """Send a message to the page, and select it."""
    before = page.list.count()
    send(text, ("127.0.0.1", hl7_port()))
    wait_for(lambda: page.list.count() > before)
    page.list.setCurrentRow(0)
    QApplication.processEvents()


def words(page):
    return "\n".join(label.text() for label in page.findChildren(QLabel) if label.isVisible())


def test_register_from_a_message(window, answers):
    shown, reply = answers
    page = open_page(window)
    arrive(page, NEW)
    assert "New patient: Vera Demovisitor" in words(page) and "Penicillin" in words(page)
    assert page.details.horizontalScrollBar().maximum() == 0  # nothing is cut
    assert page.findChild(QPlainTextEdit).toPlainText().startswith("MSH|")
    reply.agree = False
    page.accept_button.click()
    assert search_patients("Demovisitor") == []
    reply.agree = True
    page.accept_button.click()
    assert "Register Vera Demovisitor, born 12 Jun 1985?" in shown[-1]
    assert window.pages.currentWidget() is window.patients_page
    assert window.patients_page.patient["last_name"] == "Demovisitor"
    assert page.list.count() == 0


def test_update_shows_before_and_after(window, answers):
    page = open_page(window)
    arrive(page, NEW)
    page.accept_button.click()
    window.open_page(page)
    arrive(page, UPDATE)
    assert page.wristband.isVisible() and page.wristband.name.text() == "Vera Demovisitor"
    assert "+00 000 00 00 77  →  +00 000 00 00 99" in words(page)
    page.accept_button.click()
    assert window.patients_page.patient["phone"] == "+00 000 00 00 99"


def test_appointment_and_reject(window, answers):
    page = open_page(window)
    arrive(page, APPOINTMENT)
    assert page.wristband.name.text() == "Celia Demostone"
    assert "Ada Demoheart" in words(page) and "Book it on the page" in words(page)
    page.reject_button.click()
    assert "Celia Demostone, born 29 Feb 1972, ID 4" in answers[0][-1]
    assert page.list.count() == 0 and "Rejected" in page.message.text()


def test_new_message_does_not_change_the_one_on_the_screen(window):
    page = open_page(window)
    arrive(page, NEW)
    selected = page.list.selected_value()
    send(APPOINTMENT, ("127.0.0.1", hl7_port()))
    wait_for(lambda: page.list.count() == 2)
    assert page.list.selected_value() == selected == page.review["message_id"]


def test_send_from_the_patient(window, answers):
    page = open_page(window)
    window.patients_page.list.setCurrentRow(0)
    window.open_page(window.patients_page)
    name = window.patients_page.wristband.name.text()
    window.patients_page.hl7_button.click()
    wait_for(lambda: window.patients_page.task is None)
    assert f"{name} was accepted by" in window.patients_page.message.text()
    assert name in answers[0][-1]
    page.filter.control.select_value("out")
    assert page.list.count() == 1


def test_patient_list_keeps_its_width(window):
    window.resize(1280, 800)
    QApplication.processEvents()
    assert window.patients_page.list.width() > 280


def test_port_in_use_and_stop(window):
    other = Receiver(hl7_port(), lambda raw: "")
    other.start()
    page = window.hl7_page
    window.open_page(page)
    page.receiver_button.click()
    assert "already in use" in page.message.text() and page.receiver is None
    other.stop()
    page.receiver_button.click()
    page.receiver_button.click()
    assert page.receiver is None and "stopped" in page.receiver_status.text()


def test_leaving_stops_the_receiver(window):
    page = open_page(window)
    window.wait_for_tasks()
    assert page.receiver is None
