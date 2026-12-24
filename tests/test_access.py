"""What each role must NOT be able to do, tested without any screen."""
import sqlite3
from datetime import date, time

import pytest

from meddesk import hl7_inbox, users
from meddesk.access import (COMMAND_LINE, NotAllowed, audit_entries, end_session,
                            start_session)
from meddesk.appointments import add_appointment, cancel_appointment, list_appointments
from meddesk.doctors import list_doctors
from meddesk.fhir_client import FhirError
from meddesk.fhir_export import export_all
from meddesk.fhir_transfer import (check_can_send, import_patient, read_from_server,
                                   search_server)
from meddesk.notes import add_note, list_notes
from meddesk.patients import (add_patient, find_same_person, get_patient, link_for_patient,
                              list_patients, patient_for_link, save_fhir_link, search_patients,
                              similar_name_numbers, update_patient)
from meddesk.pdf_export import export_patient_pdf
from meddesk.reuse_export import export_for_reuse
from meddesk.scans import list_scans, load_scan

# A doctor may not see this patient, and it is not the patient's own record.
OTHER = 3
PERSON = {"first_name": "Tara", "last_name": "Demotest",
          "birth_date": date(1988, 3, 7), "gender": "female"}

# Every function of the logic layer: name -> a call with patient OTHER.
CALLS = {
    "get_patient": lambda: get_patient(OTHER),
    "search_patients": search_patients,
    "similar_name_numbers": similar_name_numbers,
    "list_patients": list_patients,
    "add_patient": lambda: add_patient(PERSON),
    "update_patient": lambda: update_patient(OTHER, PERSON),
    "find_same_person": lambda: find_same_person("A", "B", date(1990, 1, 1)),
    "link_for_patient": lambda: link_for_patient("server", OTHER),
    "patient_for_link": lambda: patient_for_link("server", "1"),
    "save_fhir_link": lambda: save_fhir_link("server", "1", OTHER),
    "list_appointments": lambda: list_appointments(OTHER),
    "all_appointments": list_appointments,
    "add_appointment": lambda: add_appointment(OTHER, 1, date(2027, 2, 1), time(9), 30, "Consultation"),
    "cancel_appointment": lambda: cancel_appointment(1),
    "list_doctors": list_doctors,
    "add_note": lambda: add_note(OTHER, "Text"),
    "list_notes": lambda: list_notes(OTHER),
    "list_scans": lambda: list_scans(OTHER),
    "load_scan": lambda: load_scan(1, {"patient_id": OTHER}),
    "export_patient_pdf": lambda: export_patient_pdf(OTHER),
    "search_server": lambda: search_server("demo"),
    "read_from_server": lambda: read_from_server("1"),
    "import_patient": lambda: import_patient({"id": "1"}),
    "check_can_send": lambda: check_can_send(OTHER),
    "list_messages": hl7_inbox.list_messages,
    "review": lambda: hl7_inbox.review(1),
    "accept": lambda: hl7_inbox.accept(1, {}),
    "reject": lambda: hl7_inbox.reject(1),
    "check_can_send_hl7": lambda: hl7_inbox.check_can_send_hl7(OTHER),
    "send_patient": lambda: hl7_inbox.send_patient(OTHER),
    "last_sent": lambda: hl7_inbox.last_sent(OTHER),
    "export_all": export_all,
    "export_for_reuse": export_for_reuse,
    "list_users": users.list_users,
    "add_user": lambda: users.add_user({}),
    "set_active": lambda: users.set_active(1, False),
    "reset_password": lambda: users.reset_password(1),
    "audit_entries": audit_entries,
}
ALLOWED = {
    "nobody": set(),
    "reception": {"get_patient", "search_patients", "add_patient", "update_patient",
                  "similar_name_numbers",
                  "find_same_person", "link_for_patient", "patient_for_link", "save_fhir_link",
                  "list_appointments", "add_appointment", "cancel_appointment", "list_doctors",
                  "export_patient_pdf", "search_server", "read_from_server", "import_patient",
                  "check_can_send", "list_messages", "review", "accept", "reject",
                  "check_can_send_hl7", "send_patient", "last_sent"},
    "ada": {"search_patients", "similar_name_numbers"},  # OTHER is not Ada's patient
    "alma": {"search_patients"},  # OTHER is not Alma
    "admin": {"list_doctors", "list_users", "add_user", "set_active", "reset_password",
              "audit_entries"},
}


@pytest.fixture
def as_user(people):
    def switch(username):
        end_session()
        if username != "nobody":
            users.log_in(username, people[username])
    return switch


@pytest.mark.parametrize("username", ALLOWED)
def test_every_function_checks_the_role(as_user, username):
    as_user(username)
    refused = set()
    for name, call in CALLS.items():
        try:
            call()
        except NotAllowed:
            refused.add(name)
        except (ValueError, FhirError):
            pass  # allowed, but the data in this test is not complete
    assert set(CALLS) - refused == ALLOWED[username]


def test_doctor_sees_own_patients_only(as_user):
    own = {a["patient_id"] for a in list_appointments()
           if a["doctor_id"] == 1 and a["status"] != "cancelled"}
    own |= {p["patient_id"] for p in list_patients() if p["doctor_id"] == 1}
    assert 0 < len(own) < 20 and OTHER not in own
    as_user("ada")
    assert {p["patient_id"] for p in search_patients()} == own
    assert search_patients(str(OTHER)) == []
    for number in range(1, 21):
        if number in own:
            assert get_patient(number)["patient_id"] == number
        else:
            with pytest.raises(NotAllowed):
                get_patient(number)


def test_similar_name_of_another_doctors_patient_gives_a_warning(as_user):
    as_user("ada")
    assert [p["patient_id"] for p in search_patients("Alma")] == [2]  # not patient 1
    assert 2 in similar_name_numbers()


def test_similar_names_tell_nothing_about_the_other_patient(as_user):
    as_user("ada")
    # Exactly the doctor's own number: no name, no number of the other patient.
    assert similar_name_numbers() == {2}
    with pytest.raises(NotAllowed):
        get_patient(1)


def test_a_booking_gives_access_and_cancelling_it_takes_it_away(as_user):
    number = CALLS["add_appointment"]()
    as_user("ada")
    assert get_patient(OTHER)
    as_user("reception")
    cancel_appointment(number)
    as_user("ada")
    with pytest.raises(NotAllowed):
        get_patient(OTHER)


def test_patient_sees_only_themselves(as_user):
    as_user("alma")
    assert [p["patient_id"] for p in search_patients()] == [1]
    assert get_patient(1)["first_name"] == "Alma"
    assert {a["patient_id"] for a in list_appointments(1)} <= {1}
    with pytest.raises(NotAllowed):
        list_notes(1)  # not shown to patients in this version


def test_refusal_does_not_say_whether_the_patient_exists(as_user):
    as_user("ada")
    messages = []
    for number in (OTHER, 999):
        with pytest.raises(NotAllowed) as error:
            get_patient(number)
        messages.append(str(error.value).replace(str(number), "N"))
    assert messages[0] == messages[1]


def test_notes_are_signed_and_cannot_be_changed(as_user, database):
    as_user("ada")
    own = search_patients()[0]["patient_id"]
    add_note(own, " First visit. ")
    add_note(own, "Correction.")
    notes = list_notes(own)
    assert [note["text"] for note in notes] == ["Correction.", "First visit."]
    assert notes[0]["doctor_name"] == "Ada Demoheart"
    with pytest.raises(ValueError, match="Write the note"):
        add_note(own, "  ")
    for statement in ("UPDATE clinical_note SET text = 'x'", "DELETE FROM clinical_note"):
        with pytest.raises(sqlite3.IntegrityError, match="cannot be changed"):
            database.execute(statement)


def test_audit_log_says_who_did_what(as_user):
    as_user("reception")
    for _ in range(3):
        get_patient(1)  # the screen refreshes: still one visit
    get_patient(3)
    get_patient(1)
    as_user("ada")
    with pytest.raises(NotAllowed):
        get_patient(OTHER)
    start_session(COMMAND_LINE)
    lines = [(e["name"], e["action"], e["patient_id"]) for e in reversed(audit_entries())]
    assert lines[-6:] == [
        ("Rita Demodesk", "Logged in", None), ("Rita Demodesk", "Opened patient", 1),
        ("Rita Demodesk", "Opened patient", 3), ("Rita Demodesk", "Opened patient", 1),
        ("Ada Demoheart", "Logged in", None), ("Ada Demoheart", "Access refused", OTHER)]
    assert {e["patient_id"] for e in audit_entries(patient_id=3)} == {3}


@pytest.mark.parametrize("statement", [
    "UPDATE audit_log SET username = 'x'", "DELETE FROM audit_log"])
def test_audit_log_cannot_be_changed(people, database, statement):
    with pytest.raises(sqlite3.IntegrityError, match="cannot be changed"):
        database.execute(statement)


def test_edit_a_patient(as_user):
    as_user("reception")
    before = get_patient(2)
    data = {key: before[key] for key in (
        "first_name", "last_name", "gender", "phone", "email", "address", "city", "postcode",
        "insurance", "contact_name", "contact_relation", "contact_phone", "blood_type",
        "notes", "doctor_id")}
    data["birth_date"] = date.fromisoformat(before["birth_date"])
    update_patient(2, data)  # nothing changed, so nothing is written
    update_patient(2, {**data, "phone": "+00 9", "allergy_status": "recorded",
                       "allergies": ["Latex", "Aspirin"]})
    after = get_patient(2)
    assert {key for key in after if after[key] != before[key]} == {
        "phone", "allergy_status", "allergies"}
    with pytest.raises(ValueError, match="last name"):
        update_patient(2, {**data, "last_name": ""})
    start_session(COMMAND_LINE)
    edits = [e for e in audit_entries() if e["action"] == "Edited patient"]
    assert len(edits) == 1
    assert set(edits[0]["detail"].split(", ")) == {"phone", "allergy_status", "allergies"}
    assert "Latex" not in edits[0]["detail"]


def test_demo_patient_with_a_changed_phone_is_not_sent(people):
    patient = get_patient(1)
    assert check_can_send(1)
    data = {key: patient[key] for key in patient
            if key not in ("patient_id", "doctor_name", "allergies")}
    update_patient(1, {**data, "birth_date": date(1990, 4, 5), "allergies": ["Penicillin"],
                       "phone": "a real number"})
    with pytest.raises(ValueError, match="invented"):
        check_can_send(1)
