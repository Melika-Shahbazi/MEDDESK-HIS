"""Bug 4: an appointment needs a patient and a doctor that exist."""
from datetime import date, time

import pytest

from meddesk.appointments import add_appointment, list_appointments
from meddesk.clock import clinic_period
from meddesk.demo_data import load_demo_data

DAY = date(2027, 1, 11)


@pytest.fixture(autouse=True)
def demo_data(temporary_data_folder):
    load_demo_data()


def test_appointment_is_saved_with_time_zone():
    number = add_appointment(1, 2, DAY, time(9), 45, "Consultation", reason=" Check ")
    saved = [a for a in list_appointments(1) if a["appointment_id"] == number][0]
    assert saved["start_at"] == "2027-01-11T09:00:00+01:00"
    assert saved["end_at"] == "2027-01-11T09:45:00+01:00"
    assert saved["patient_name"] == "Alma Demobirch"
    assert saved["doctor_name"] == "Bruno Demonerve"
    assert (saved["reason"], saved["notes"]) == ("Check", None)


@pytest.mark.parametrize("patient_id, doctor_id, message", [
    (999, 1, "Patient 999 does not exist"),
    (1, 999, "Doctor 999 does not exist"),
])
def test_missing_people_are_explained_and_nothing_is_saved(patient_id, doctor_id, message):
    before = len(list_appointments())
    with pytest.raises(ValueError, match=message):
        add_appointment(patient_id, doctor_id, DAY, time(9), 30, "Consultation")
    assert len(list_appointments()) == before


@pytest.mark.parametrize("change, message", [
    ({"minutes": 0}, "at least 1 minute"),
    ({"status": "completed"}, "status"),
    ({"priority": "high"}, "priority"),
    ({"appointment_type": " "}, "type"),
])
def test_wrong_input_is_explained(change, message):
    values = {"minutes": 30, "appointment_type": "Consultation", **change}
    with pytest.raises(ValueError, match=message):
        add_appointment(1, 1, DAY, time(9), **values)


def test_list_can_be_limited_to_one_patient():
    assert len(list_appointments()) == 40
    assert {a["patient_id"] for a in list_appointments(5)} == {5}


def test_length_stays_right_when_the_clocks_change():
    # On 28 March 2027 the clock jumps from 02:00 to 03:00.
    assert clinic_period(date(2027, 3, 28), time(1, 45), 30) == (
        "2027-03-28T01:45:00+01:00", "2027-03-28T03:15:00+02:00")
