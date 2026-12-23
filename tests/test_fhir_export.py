"""Bug 2: the FHIR export must be valid.

The library checks structure, types and time zones against FHIR R4B (4.3).
It does not check codes such as gender and status, so those are tested here
against the lists copied from the FHIR R4 (4.0.1) pages.
"""
from datetime import date, time

import pytest
from fhir.resources.R4B.allergyintolerance import AllergyIntolerance
from fhir.resources.R4B.appointment import Appointment
from fhir.resources.R4B.patient import Patient

from meddesk.appointments import STATUSES, add_appointment, list_appointments
from meddesk.demo_data import load_demo_data
from meddesk.fhir_export import allergy_resources, appointment_resource, patient_resource
from meddesk.patients import GENDERS, add_patient, get_patient, list_patients

R4_GENDERS = {"male", "female", "other", "unknown"}
R4_APPOINTMENT_STATUSES = {
    "proposed", "pending", "booked", "arrived", "fulfilled", "cancelled",
    "noshow", "entered-in-error", "checked-in", "waitlist"}

MINIMAL = {"first_name": "Test", "last_name": "Demoperson",
           "birth_date": date(1990, 4, 5), "gender": "unknown"}


def test_our_codes_exist_in_fhir_r4():
    assert set(GENDERS) <= R4_GENDERS
    assert set(STATUSES) <= R4_APPOINTMENT_STATUSES


def test_all_demo_records_are_valid():
    load_demo_data()
    patients, appointments = list_patients(), list_appointments()
    assert (len(patients), len(appointments)) == (20, 40)
    for patient in patients:
        Patient.model_validate(patient_resource(patient))
        for allergy in allergy_resources(patient):
            AllergyIntolerance.model_validate(allergy)
    for appointment in appointments:
        Appointment.model_validate(appointment_resource(appointment))


def test_patient_with_only_required_fields_is_valid(database):
    resource = patient_resource(get_patient(add_patient(MINIMAL)))
    Patient.model_validate(resource)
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
