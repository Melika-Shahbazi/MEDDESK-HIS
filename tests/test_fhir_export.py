"""Bug 2: the FHIR export must be valid.

Every resource is checked twice: with the official R4 schema (which knows the
allowed codes) and with the fhir.resources library (which knows real dates).
"""
from datetime import date, time

import pytest
from fhir.resources.R4B.allergyintolerance import AllergyIntolerance
from fhir.resources.R4B.appointment import Appointment
from fhir.resources.R4B.patient import Patient

from meddesk.appointments import STATUSES, add_appointment, list_appointments
from meddesk.demo_data import load_demo_data
from meddesk.fhir_export import allergy_resources, appointment_resource, patient_resource
from meddesk.fhir_validation import fhir_errors
from meddesk.patients import GENDERS, add_patient, get_patient, list_patients

MINIMAL = {"first_name": "Test", "last_name": "Demoperson",
           "birth_date": date(1990, 4, 5), "gender": "unknown"}


def check(model, resource):
    """Fail if one of the two validators finds a problem."""
    assert fhir_errors(resource) == []
    model.model_validate(resource)


@pytest.mark.parametrize("gender", GENDERS)
def test_every_gender_code_is_valid(database, gender):
    check(Patient, patient_resource(get_patient(add_patient({**MINIMAL, "gender": gender}))))


@pytest.mark.parametrize("status", STATUSES)
def test_every_status_code_is_valid(status):
    load_demo_data()
    number = add_appointment(1, 1, date(2027, 2, 1), time(9), 30, "Consultation", status=status)
    row = [a for a in list_appointments(1) if a["appointment_id"] == number][0]
    check(Appointment, appointment_resource(row))


def test_all_demo_records_are_valid():
    load_demo_data()
    patients, appointments = list_patients(), list_appointments()
    assert (len(patients), len(appointments)) == (20, 40)
    for patient in patients:
        check(Patient, patient_resource(patient))
        for allergy in allergy_resources(patient):
            check(AllergyIntolerance, allergy)
    for appointment in appointments:
        check(Appointment, appointment_resource(appointment))


def test_patient_with_only_required_fields_is_valid(database):
    resource = patient_resource(get_patient(add_patient(MINIMAL)))
    check(Patient, resource)
    assert set(resource) == {"resourceType", "id", "identifier", "name", "gender", "birthDate"}


def test_appointment_content():
    load_demo_data()
    number = add_appointment(1, 2, date(2027, 7, 12), time(9), 30, "Consultation",
                             status="fulfilled", priority="urgent")
    row = [a for a in list_appointments(1) if a["appointment_id"] == number][0]
    resource = appointment_resource(row)
    assert resource["status"] == "fulfilled"
    assert resource["start"] == "2027-07-12T09:00:00+02:00"
    assert resource["priority"] == 3
    assert resource["participant"][0]["actor"]["reference"] == "Patient/1"
    assert "comment" not in resource


@pytest.mark.parametrize("status, allergies, expected", [
    ("not_recorded", [], []),
    ("none_known", [], ["No known allergy"]),
    ("recorded", ["Latex", "Aspirin"], ["Latex", "Aspirin"]),
])
def test_three_allergy_states_stay_different(database, status, allergies, expected):
    number = add_patient({**MINIMAL, "allergy_status": status, "allergies": allergies})
    resources = allergy_resources(get_patient(number))
    assert [resource["code"]["text"] for resource in resources] == expected
