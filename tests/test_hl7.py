"""HL7 v2: right replies, nothing lost, nothing changed without a person."""
import socket
import time as clock
from contextlib import closing
from datetime import date, datetime

import pytest
from hl7apy.consts import VALIDATION_LEVEL
from hl7apy.parser import parse_message

from meddesk import hl7_inbox
from meddesk.access import audit_entries
from meddesk.database import connect
from meddesk.demo_hl7 import demo_messages
from meddesk.hl7_inbox import accept, list_messages, receive, reject, review, send_patient
from meddesk.hl7_messages import (Hl7Error, build_ack, build_adt, escape, read_ack, read_header,
                                  read_message, read_time, unescape)
from meddesk.hl7_network import END, START, Receiver, send
from meddesk.patients import get_patient, search_patients

DEMO = [text for _, text in demo_messages(4)]
NEW, UPDATE, APPOINTMENT, NO_ID, PRODUCTION = DEMO


def reply_to(text) -> list[str]:
    """Return [answer, control ID, error code] of the reply."""
    lines = {line[:3]: line.split("|") for line in receive(text.encode()).split("\r") if line}
    code = lines["ERR"][3].split("^")[0] if "ERR" in lines else ""
    return [lines["MSA"][1], lines["MSA"][2], code]


def received(text) -> int:
    assert reply_to(text)[0] == "AA"
    return list_messages()[0]["message_id"]


def agree(message_id) -> int:
    return accept(message_id, review(message_id))


@pytest.fixture
def receiver(people, hl7_ports):
    running = Receiver(hl7_ports, receive)
    running.start()
    yield running
    running.stop()


# ---- Replies (bug 6) ----

@pytest.mark.parametrize("text, expected", [
    (NEW, ["AA", "DEMO-1", ""]),
    (APPOINTMENT, ["AA", "DEMO-3", ""]),
    (NO_ID, ["AE", "DEMO-4", "101"]),
    (PRODUCTION, ["AR", "DEMO-5", "202"]),
    (NEW.replace("ADT^A28^ADT_A05", "ORU^R01^ORU_R01"), ["AR", "DEMO-1", "200"]),
    (NEW.replace("^A28^", "^A40^"), ["AR", "DEMO-1", "201"]),
    (NEW.replace("|2.5|", "|2.9|"), ["AR", "DEMO-1", "203"]),
    (NEW.replace("PV1||N\r", ""), ["AE", "DEMO-1", "101"]),
    (NEW.replace("Demovisitor^Vera", ""), ["AE", "DEMO-1", "101"]),
    (NEW.replace("UNICODE UTF-8", "8859/1"), ["AE", "DEMO-1", "103"]),
    ("hello", ["AE", "", "101"]),
    ("", ["AE", "", "101"]),
])
def test_reply_says_what_happened(people, text, expected):
    assert reply_to(text) == expected
    assert len(list_messages()) == (expected[0] == "AA")
    if expected[0] != "AA":
        assert audit_entries()[0]["action"] == "Refused HL7 message"


def test_our_messages_are_valid_hl7(people):
    texts = [build_adt(get_patient(number), "A28")[0] for number in range(1, 21)]
    texts += [receive(text.encode()) for text in DEMO]
    for text in texts:
        assert parse_message(text, validation_level=VALIDATION_LEVEL.STRICT).validate()


def test_problem_of_our_own_is_not_a_yes(people, monkeypatch):
    def broken(*_):
        raise RuntimeError("disk full")
    monkeypatch.setattr(hl7_inbox, "save_received", broken)
    assert reply_to(NEW) == ["AR", "DEMO-1", "207"]


def test_same_message_twice_is_kept_once(people):
    assert reply_to(NEW)[0] == reply_to(NEW)[0] == "AA"
    assert len(list_messages()) == 1
    assert reply_to(NEW.replace("Vera", "Nina")) == ["AE", "DEMO-1", "205"]


# ---- The inbox ----

def test_nothing_changes_before_a_person_accepts(people):
    number = received(NEW)
    assert search_patients("Demovisitor") == []
    patient = get_patient(agree(number))
    assert (patient["first_name"], patient["birth_date"], patient["phone"]) == (
        "Vera", "1985-06-12", "+00 000 00 00 77")
    assert patient["allergy_status"] == "not_recorded"  # never "none known"
    with pytest.raises(ValueError, match="not waiting"):
        hl7_inbox.reject(number)


def test_allergies_in_a_message_are_shown_not_copied(people):
    assert "Penicillin" in review(received(NEW))["warnings"][0]


def test_update_finds_the_patient_and_keeps_the_rest(people):
    patient_id = agree(received(NEW))
    number = received(UPDATE)
    assert review(number)["changes"] == {"phone": ("+00 000 00 00 77", "+00 000 00 00 99")}
    assert agree(number) == patient_id
    assert get_patient(patient_id)["address"] == "77 Example Street"
    assert len(search_patients("Demovisitor")) == 1
    edit = next(e for e in audit_entries() if e["action"] == "Edited patient")
    assert edit["detail"] == f"HL7 message {number}: phone"


def test_empty_keeps_a_value_and_quotes_delete_it(people):
    patient_id = agree(received(NEW))
    empty = UPDATE.replace("+00 000 00 00 99", "")
    assert review(received(empty))["changes"] == {}
    delete = UPDATE.replace("^PRN^PH^^^^^^^^^+00 000 00 00 99", '""').replace("DEMO-2", "DEMO-9")
    agree(received(delete))
    assert get_patient(patient_id)["phone"] is None


def test_same_number_of_another_hospital_is_another_person(people):
    agree(received(NEW))
    other = NEW.replace("^^^DEMOCLINIC^MR", "^^^OTHERCLINIC^MR").replace("DEMO-1", "DEMO-8")
    seen = review(received(other))
    assert seen["kind"] == "new" and "already has a patient" in seen["warnings"][-1]


def test_appointment_finds_the_patient_inside_its_group(people):  # bug 5
    seen = review(received(APPOINTMENT))
    assert seen["patient"]["patient_id"] == 4 and seen["problem"] == ""
    assert seen["message"]["appointment"]["doctor"] == "Ada Demoheart"
    assert seen["message"]["appointment"]["start"].isoformat() == "2027-02-01T10:00:00+01:00"
    wrong = APPOINTMENT.replace("19720229", "19720228").replace("DEMO-3", "DEMO-7")
    assert "another person" in review(received(wrong))["problem"]


def test_unknown_meddesk_number_is_not_registered_again(people):
    seen = review(received(NEW.replace("C-77^^^DEMOCLINIC", "999^^^MEDDESK")))
    assert "no patient with ID 999" in seen["problem"]


def test_patient_changed_meanwhile_stops_the_change(people):
    patient_id = agree(received(NEW))
    number = received(UPDATE)
    seen = review(number)
    with closing(connect()) as connection, connection:
        connection.execute("UPDATE patient SET phone = '+00 5' WHERE patient_id = ?", (patient_id,))
    with pytest.raises(ValueError, match="changed meanwhile"):
        accept(number, seen)
    assert get_patient(patient_id)["phone"] == "+00 5"
    assert review(number)["status"] == "waiting"


def test_reject_keeps_the_text(people):
    number = received(NEW)
    reject(number)
    assert list_messages(waiting_only=True) == []
    assert list_messages()[0]["text"] == NEW and search_patients("Demovisitor") == []


# ---- Text ----

@pytest.mark.parametrize("text", ["O^Brien|x", "a\\b", "A&B~C", "Zoë", "\\F\\", ""])
def test_separators_in_a_name_are_safe(text):
    assert unescape(escape(text)) == text
    assert not set(escape(text)) & set("|^&~")


def test_a_name_cannot_add_a_segment(people):
    patient = {**get_patient(1), "last_name": "Demo\rPID|2||9", "first_name": "A^B"}
    data = read_message(build_adt(patient, "A28")[0])["data"]
    assert (data["last_name"], data["first_name"]) == ("Demo PID|2||9", "A^B")


def test_our_message_says_the_same_as_the_record(people):
    for number in range(1, 21):
        patient = get_patient(number)
        message = read_message(build_adt(patient, "A31")[0])
        assert (message["source"], message["source_id"]) == ("MEDDESK", str(number))
        for field, value in message["data"].items():
            expected = date.fromisoformat(patient[field]) if field == "birth_date" else patient[field]
            assert value == expected


@pytest.mark.parametrize("text, expected", [
    ("20270201100000+0000", "2027-02-01T11:00:00+01:00"),
    ("202707011000", "2027-07-01T10:00:00+02:00"),
    ("20270201100000.1234-0500", "2027-02-01T16:00:00+01:00"),
    ("20270201", "2027-02-01T00:00:00+01:00"),
    ("2027", None), ("20271301", None), ("", None),
])
def test_times(text, expected):
    moment = read_time(text)
    assert (moment.isoformat() if moment else None) == expected


def test_reply_must_be_about_our_message():
    header = read_header(NEW)
    assert read_ack(build_ack(header), "DEMO-1") == ("AA", "")
    refused = build_ack(header, Hl7Error("No | ID", "101"))
    assert read_ack(refused, "DEMO-1") == ("AE", "No | ID")
    for text, number in ((build_ack(header), "OTHER"), ("nonsense", "DEMO-1")):
        with pytest.raises(ValueError):
            read_ack(text, number)


# ---- Network ----

def test_message_in_small_pieces_and_two_at_once(receiver):
    with socket.create_connection(("127.0.0.1", receiver.port), timeout=5) as connection:
        data = START + NEW.encode() + END + START + UPDATE.encode() + END
        for position in range(0, len(data), 97):
            connection.sendall(data[position:position + 97])
        answers = b""
        while answers.count(END) < 2:
            answers += connection.recv(4096)
    assert b"MSA|AA|DEMO-1" in answers and b"MSA|AA|DEMO-2" in answers


def test_a_silent_sender_does_not_block_stopping(receiver):
    with socket.create_connection(("127.0.0.1", receiver.port)):
        clock.sleep(0.3)
        started = clock.monotonic()
        receiver.stop()
        assert clock.monotonic() - started < 2


def test_receiver_survives_nonsense(receiver):
    with socket.create_connection(("127.0.0.1", receiver.port)) as connection:
        connection.sendall(b"GET / HTTP/1.1\r\n\r\n")
    assert "MSA|AA|DEMO-1" in send(NEW, ("127.0.0.1", receiver.port))


def test_receiver_is_for_this_computer_only(receiver):
    assert receiver.socket.getsockname()[0] == "127.0.0.1"


def test_send_new_then_update(receiver):
    assert "new person" in send_patient(1)
    assert "update" in send_patient(1)
    assert [m["event"] for m in list_messages("out")] == ["ADT^A31", "ADT^A28"]
    assert review(list_messages()[0]["message_id"])["changes"] == {}


def test_send_problems_are_explained(people, hl7_ports, monkeypatch):
    with pytest.raises(ValueError, match="Nobody is listening"):
        send_patient(1)
    for answer, message, status in [
        (lambda _raw: build_ack({**read_header(NEW), "control_id": "X"}), "no usable reply", "no answer"),
        (lambda raw: build_ack(read_header(raw.decode()), Hl7Error("Unknown ward", "103")),
         "refused the message .AE.: Unknown ward", "refused"),
    ]:
        other = Receiver(hl7_ports, answer)
        other.start()
        try:
            with pytest.raises(ValueError, match=message):
                send_patient(1)
        finally:
            other.stop()
        assert list_messages("out")[0]["status"] == status


def test_only_demo_patients_leave_this_computer(people, monkeypatch):
    monkeypatch.setenv("MEDDESK_HL7_SEND_TO", "192.0.2.10:2575")
    with closing(connect()) as connection, connection:
        connection.execute("UPDATE patient SET phone = '+00 5' WHERE patient_id = 1")
    with pytest.raises(ValueError, match="demo patients"):
        send_patient(1)
    assert list_messages("out") == []
