"""The validator must catch the mistakes that fhir.resources lets through."""
import pytest
from fhir.resources.R4B.appointment import Appointment

from meddesk.fhir_validation import fhir_errors

PATIENT = {"resourceType": "Patient", "id": "1", "gender": "female", "birthDate": "1990-04-05"}
APPOINTMENT = {"resourceType": "Appointment", "id": "1", "status": "booked",
               "start": "2027-01-11T09:00:00+01:00", "end": "2027-01-11T09:30:00+01:00",
               "participant": [{"actor": {"display": "Test"}, "status": "accepted"}]}


def test_valid_resources_have_no_errors():
    assert fhir_errors(PATIENT) == []
    assert fhir_errors(APPOINTMENT) == []


def test_wrong_status_is_caught_although_the_library_accepts_it():
    wrong = {**APPOINTMENT, "status": "completed"}
    Appointment.model_validate(wrong)  # no error: this is the gap
    assert "'completed' is not one of" in fhir_errors(wrong)[0]


@pytest.mark.parametrize("wrong", [
    {**PATIENT, "gender": "prefer not to say"},
    {**PATIENT, "birthDate": "05/04/1990"},
    {**PATIENT, "nickname": "Al"},
    {**APPOINTMENT, "start": "2027-01-11T09:00:00"},  # no time zone
    {"resourceType": "Appointment", "id": "1", "status": "booked"},  # no participant
    {"resourceType": "Patiant"},
    {"resourceType": "HumanName"},  # a data type, not a resource
    {},
])
def test_other_mistakes_are_caught(wrong):
    assert fhir_errors(wrong)
