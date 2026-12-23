"""Bug 4: an appointment needs a patient and a doctor that exist."""
import sqlite3
from contextlib import closing
from datetime import date, time

import pytest

from meddesk.appointments import (DoubleBooking, add_appointment, cancel_appointment,
                                  list_appointments)
from meddesk.clock import clinic_period
from meddesk.database import connect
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


FREE_DAY = date(2027, 3, 1)  # the demo data has nothing on this day


@pytest.mark.parametrize("start, minutes, is_free", [
    (time(9, 0), 30, False),   # the same time
    (time(9, 15), 30, False),  # starts during the other one
    (time(8, 45), 30, False),  # ends during the other one
    (time(8, 0), 120, False),  # around the other one
    (time(8, 30), 30, True),   # ends when the other one starts
    (time(9, 30), 30, True),   # starts when the other one ends
])
def test_double_booking(start, minutes, is_free):
    add_appointment(1, 1, FREE_DAY, time(9), 30, "Consultation")
    if is_free:
        add_appointment(2, 1, FREE_DAY, start, minutes, "Consultation")
    else:
        with pytest.raises(DoubleBooking, match="busy from 09:00 to 09:30"):
            add_appointment(2, 1, FREE_DAY, start, minutes, "Consultation")
    add_appointment(2, 2, FREE_DAY, start, minutes, "Consultation")  # another doctor is free


def test_database_refuses_double_booking_without_our_check():
    first = add_appointment(1, 1, FREE_DAY, time(9), 30, "Consultation")
    second = add_appointment(2, 1, FREE_DAY, time(10), 30, "Consultation")
    with closing(connect()) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="double booking"):
            connection.execute(
                "INSERT INTO appointment (patient_id, doctor_id, appointment_type, start_at, end_at)"
                " SELECT patient_id, doctor_id, appointment_type, start_at, end_at"
                " FROM appointment WHERE appointment_id = ?", (first,))
        with pytest.raises(sqlite3.IntegrityError, match="double booking"):
            connection.execute(
                "UPDATE appointment SET (start_at, end_at) = (SELECT start_at, end_at"
                " FROM appointment WHERE appointment_id = ?) WHERE appointment_id = ?",
                (first, second))


def test_cancelling_frees_the_time_and_keeps_the_record():
    number = add_appointment(1, 1, FREE_DAY, time(9), 30, "Consultation")
    cancel_appointment(number)
    saved = [a for a in list_appointments(1) if a["appointment_id"] == number][0]
    assert saved["status"] == "cancelled"
    add_appointment(2, 1, FREE_DAY, time(9), 30, "Consultation")
    with pytest.raises(ValueError, match="This one is: Cancelled"):
        cancel_appointment(number)
    with pytest.raises(ValueError, match="does not exist"):
        cancel_appointment(9999)
