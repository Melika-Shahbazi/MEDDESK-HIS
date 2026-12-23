"""The schema must refuse wrong data, whichever screen sends it."""
import sqlite3
from datetime import date, time

import pytest

from meddesk.clock import clinic_timestamp
from meddesk.config import database_path
from meddesk.database import create_tables

START = "2027-01-11T09:00:00+01:00"
END = "2027-01-11T09:30:00+01:00"


def add_patient(database, **changes):
    """Insert a valid patient, with some values changed by the test."""
    values = {"first_name": "Test", "last_name": "Demoperson",
              "birth_date": "1990-04-05", "gender": "female", **changes}
    columns = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    return database.execute(
        f"INSERT INTO patient ({columns}) VALUES ({marks})", tuple(values.values())
    ).lastrowid


def add_appointment(database, patient_id, doctor_id, start=START, end=END):
    database.execute(
        "INSERT INTO appointment (patient_id, doctor_id, appointment_type, start_at, end_at)"
        " VALUES (?, ?, 'Consultation', ?, ?)", (patient_id, doctor_id, start, end))


@pytest.fixture
def doctor_id(database):
    return database.execute(
        "INSERT INTO doctor (first_name, last_name, department)"
        " VALUES ('Test', 'Demodoctor', 'Cardiology')").lastrowid


def test_tables_are_created_in_the_data_folder(database, temporary_data_folder):
    names = {row["name"] for row in database.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"doctor", "patient", "appointment"} <= names
    assert database_path().parent == temporary_data_folder.resolve()


def test_creating_tables_again_keeps_the_data(database):
    add_patient(database)
    database.commit()
    create_tables()
    assert database.execute("SELECT count(*) FROM patient").fetchone()[0] == 1


def test_valid_appointment_is_accepted(database, doctor_id):
    add_appointment(database, add_patient(database), doctor_id)


def test_appointment_for_missing_patient_is_refused(database, doctor_id):
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        add_appointment(database, 999, doctor_id)


def test_appointment_for_missing_doctor_is_refused(database):
    patient_id = add_patient(database)
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        add_appointment(database, patient_id, 999)


@pytest.mark.parametrize("start, end", [
    ("2027-01-11T09:00:00", "2027-01-11T09:30:00"),  # no time zone
    (END, START),                                    # ends before it starts
    ("2027-13-11T09:00:00+01:00", END),              # month 13
])
def test_wrong_times_are_refused(database, doctor_id, start, end):
    patient_id = add_patient(database)
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        add_appointment(database, patient_id, doctor_id, start, end)


def test_offset_follows_winter_and_summer_time():
    assert clinic_timestamp(date(2027, 1, 11), time(9)) == "2027-01-11T09:00:00+01:00"
    assert clinic_timestamp(date(2027, 7, 12), time(9)) == "2027-07-12T09:00:00+02:00"


def test_allergies_are_not_recorded_by_default(database):
    add_patient(database)
    row = database.execute("SELECT allergy_status, allergies FROM patient").fetchone()
    assert tuple(row) == ("not_recorded", None)


@pytest.mark.parametrize("status, allergies", [
    ("not_recorded", None),
    ("none_known", None),
    ("recorded", "Penicillin\nLatex"),
])
def test_the_three_allergy_states_are_accepted(database, status, allergies):
    add_patient(database, allergy_status=status, allergies=allergies)


@pytest.mark.parametrize("status, allergies", [
    ("recorded", None),              # says there is a list, but there is none
    ("recorded", ""),
    ("recorded", " \n"),
    ("none_known", "Penicillin"),    # contradiction
    ("not_recorded", "Penicillin"),  # contradiction
    ("not_recorded", ""),            # empty text instead of no value
    ("", None),
    (None, None),
])
def test_unclear_allergies_are_refused(database, status, allergies):
    with pytest.raises(sqlite3.IntegrityError):
        add_patient(database, allergy_status=status, allergies=allergies)


@pytest.mark.parametrize("change", [
    {"gender": "Prefer not to say"},
    {"birth_date": "05/04/1990"},
    {"birth_date": "1990-02-30"},
])
def test_wrong_patient_values_are_refused(database, change):
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        add_patient(database, **change)


def test_number_of_a_deleted_patient_is_not_used_again(database):
    first = add_patient(database)
    database.execute("DELETE FROM patient WHERE patient_id = ?", (first,))
    assert add_patient(database) > first
