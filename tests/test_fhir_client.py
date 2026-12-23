"""Phase 6: search, import and send, with every problem explained."""
import copy

import pytest
import requests

from meddesk import fhir_client
from meddesk.database import create_tables
from meddesk.demo_data import load_demo_data
from meddesk.fhir_client import FhirError, check_server, read_patient, search_patients
from meddesk.fhir_transfer import import_patient, patient_from_fhir, send_demo_patient, summary
from meddesk.fhir_validation import fhir_errors
from meddesk.patients import add_patient, find_same_person, get_patient, list_patients

FOUND = {
    "resourceType": "Patient", "id": "abc-1",
    "name": [{"use": "nickname", "given": ["Al"]},
             {"use": "official", "family": "Demoimport", "given": ["Alba", "Mia"]}],
    "gender": "female", "birthDate": "1988-03-07",
    "telecom": [{"system": "email", "value": "alba@example.com"},
                {"system": "phone", "value": "+00 1"}],
    "address": [{"line": ["2 Example Street", "Box 3"], "city": "Demo City", "postalCode": "0001"}],
    "contact": [{"relationship": [{"text": "Sister"}],
                 "name": {"given": ["Ina"], "family": "Demoimport"},
                 "telecom": [{"system": "phone", "value": "+00 2"}]}],
}


@pytest.fixture(autouse=True)
def tables(server):
    create_tables()
    server.patients["abc-1"] = copy.deepcopy(FOUND)


def test_server_version_is_checked(server):
    assert check_server() == "4.0.1"
    server.version = "5.0.0"
    with pytest.raises(FhirError, match="needs R4"):
        check_server()


def test_search_and_read():
    patients, more = search_patients(" demoimport ")
    assert [summary(p) for p in patients] == [{
        "id": "abc-1", "name": "Alba Mia Demoimport",
        "birth_date": "1988-03-07", "gender": "female"}]
    assert more is False
    assert read_patient("abc-1") == FOUND
    assert search_patients("nobody") == ([], False)


@pytest.mark.parametrize("answer, message", [
    ((500, "{}"), "HTTP 500"),
    ((200, "<html>"), "not readable"),
    ((200, "[]"), "not a FHIR resource"),
    ((200, '{"resourceType": "Patient"}'), "not a list of results"),
])
def test_bad_answers_are_explained(server, answer, message):
    server.next_answer = answer
    with pytest.raises(FhirError, match=message):
        search_patients("demo")


@pytest.mark.parametrize("problem, message", [
    (requests.Timeout, "did not answer in time"),
    (requests.ConnectionError, "Check the internet connection"),
])
def test_network_problems_are_explained(monkeypatch, problem, message):
    def fail(*_, **__):
        raise problem()
    monkeypatch.setattr(fhir_client.requests, "request", fail)
    with pytest.raises(FhirError, match=message):
        search_patients("demo")


def test_empty_search_and_bad_ids_are_not_sent(server):
    with pytest.raises(FhirError, match="Enter a name"):
        search_patients("  ")
    with pytest.raises(FhirError, match="valid FHIR id"):
        read_patient("../metadata")
    assert server.requests == []
    with pytest.raises(FhirError, match="does not have this record"):
        read_patient("missing")


def test_import_saves_the_patient():
    patient = get_patient(import_patient(FOUND))
    expected = {"first_name": "Alba Mia", "last_name": "Demoimport", "birth_date": "1988-03-07",
                "gender": "female", "phone": "+00 1", "email": "alba@example.com",
                "address": "2 Example Street, Box 3", "postcode": "0001",
                "contact_name": "Ina Demoimport", "contact_relation": "Sister",
                "contact_phone": "+00 2"}
    assert {key: patient[key] for key in expected} == expected
    # The server said nothing about allergies, so MedDesk must not say "none".
    assert patient["allergy_status"] == "not_recorded"


def test_same_record_is_imported_once():
    number = import_patient(FOUND)
    with pytest.raises(ValueError, match=f"Already in MedDesk as patient {number}"):
        import_patient(FOUND)
    assert len(list_patients()) == 1


def test_same_person_is_found_under_another_id():
    data = patient_from_fhir(FOUND)
    assert find_same_person("ALBA MIA", "demoimport", data["birth_date"]) == []
    number = add_patient(data)
    assert find_same_person("ALBA MIA", "demoimport", data["birth_date"]) == [number]


@pytest.mark.parametrize("change, message", [
    ({"birthDate": "1988"}, "complete birth date"),
    ({"birthDate": None}, "not valid FHIR"),
    ({"gender": "F"}, "not valid FHIR"),
    ({"name": [{"text": "Alba Demoimport"}]}, "first and last name"),
    ({"name": []}, "first and last name"),
    ({"active": False}, "not in use"),
    ({"deceasedBoolean": True}, "has died"),
    ({"link": [{"type": "replaced-by", "other": {"reference": "Patient/2"}}]}, "replaces"),
    ({"modifierExtension": [{"url": "https://example.com/x", "valueBoolean": True}]}, "special rules"),
    ({"id": ""}, "no id"),
])
def test_unsafe_records_are_refused(change, message):
    with pytest.raises(ValueError, match=message):
        import_patient({**FOUND, **change})
    assert list_patients() == []


def test_send_demo_patient_once(server):
    load_demo_data()
    assert send_demo_patient(1) == "new-2"
    method, path, sent = server.requests[-1]
    assert (method, path) == ("POST", "/Patient")
    assert "id" not in sent
    assert sent["meta"]["security"][0]["code"] == "HTEST"
    assert sent["name"][0]["family"] == "Demobirch"
    assert fhir_errors(sent) == []
    with pytest.raises(ValueError, match="Already on the server with id new-2"):
        send_demo_patient(1)
    # It is our own patient, so it cannot be imported as a new one either.
    with pytest.raises(ValueError, match="Already in MedDesk as patient 1"):
        import_patient(read_patient("new-2"))


def test_other_patients_are_never_sent(server):
    number = import_patient(FOUND)
    with pytest.raises(ValueError, match="Only the invented demo patients"):
        send_demo_patient(number)
    assert server.requests == []


def test_failed_send_warns_that_the_record_may_have_arrived(server):
    load_demo_data()
    server.next_answer = (502, "")
    with pytest.raises(FhirError, match="may have arrived"):
        send_demo_patient(1)
