"""The reuse export must not leak who the patients are."""
import csv
import re
from contextlib import closing

import pytest

from meddesk.database import connect
from meddesk.demo_data import load_demo_data
from meddesk.reuse_export import COLUMNS, count_unique, export_for_reuse

FILES = {"patients.csv", "appointments.csv", "data_dictionary.csv", "metadata.ttl", "report.txt"}


def contains(text, secret):
    """Search for whole words: "Ada" must not match inside "metadata"."""
    return re.search(rf"(?<!\w){re.escape(secret)}(?!\w)", text, re.IGNORECASE)


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


@pytest.fixture
def folder():
    load_demo_data()
    # Free text and an unknown appointment type can hold a name.
    with closing(connect()) as connection, connection:
        connection.execute("UPDATE patient SET notes = 'SECRETNOTE'")
        connection.execute("UPDATE appointment SET notes = 'SECRETNOTE', reason = 'SECRETNOTE'")
        connection.execute("UPDATE appointment SET appointment_type = 'SECRETNOTE'"
                           " WHERE appointment_id = 1")
    return export_for_reuse()


def test_all_files_and_rows_are_there(folder):
    assert {path.name for path in folder.iterdir()} == FILES
    assert len(read_csv(folder / "patients.csv")) == 20
    assert len(read_csv(folder / "appointments.csv")) == 40


def test_no_personal_detail_is_in_any_file(folder):
    with closing(connect()) as connection:
        secrets = {"SECRETNOTE"}
        for row in connection.execute(
                "SELECT first_name, last_name, birth_date, phone, email, address, city,"
                " insurance, contact_name, contact_phone FROM patient"):
            secrets.update(row)
        for row in connection.execute("SELECT first_name, last_name, email FROM doctor"):
            secrets.update(row)
        for row in connection.execute("SELECT start_at, end_at FROM appointment"):
            secrets.update([*row, row["start_at"][:10]])
        for row in connection.execute("SELECT allergies FROM patient WHERE allergies NOT NULL"):
            secrets.update(row["allergies"].splitlines())
    assert len(secrets) > 200  # the list to search for is really filled
    for name in FILES:
        text = (folder / name).read_text(encoding="utf-8")
        found = [secret for secret in secrets if contains(text, secret)]
        assert found == [], name


def test_only_documented_columns_are_exported(folder):
    dictionary = read_csv(folder / "data_dictionary.csv")
    for file_name in ("patients.csv", "appointments.csv"):
        documented = [row["column"] for row in dictionary if row["file"] == file_name]
        assert list(read_csv(folder / file_name)[0]) == documented
    # No column holds a MedDesk number.
    names = {column[0] for columns in COLUMNS.values() for column in columns}
    assert not names & {"patient_id", "appointment_id", "doctor_id"}


def test_values_are_less_precise(folder):
    for row in read_csv(folder / "patients.csv"):
        assert len(row["birth_year"]) == 4
    for row in read_csv(folder / "appointments.csv"):
        assert len(row["month"]) == 7
        assert row["duration_minutes"] == "30"


def test_unknown_appointment_type_is_not_copied(folder):
    types = [row["appointment_type"] for row in read_csv(folder / "appointments.csv")]
    assert types.count("Other") == 1


def test_appointments_still_belong_to_the_right_patient(folder):
    # For each patient: birth year and number of appointments, before and after.
    with closing(connect()) as connection:
        before = sorted((row[0], row[1]) for row in connection.execute(
            "SELECT substr(birth_date, 1, 4), count(appointment_id) FROM patient"
            " LEFT JOIN appointment USING (patient_id) GROUP BY patient_id"))
    keys = [row["patient_key"] for row in read_csv(folder / "appointments.csv")]
    after = sorted((row["birth_year"], keys.count(row["patient_key"]))
                   for row in read_csv(folder / "patients.csv"))
    assert after == before


def test_keys_change_at_each_export_and_rows_are_in_key_order(folder):
    first = [row["patient_key"] for row in read_csv(folder / "patients.csv")]
    export_for_reuse()
    second = [row["patient_key"] for row in read_csv(folder / "patients.csv")]
    assert not set(first) & set(second)
    assert first == sorted(first)  # not in order of registration


def test_risk_check_counts_unique_patients(folder):
    people = [("1990", "female"), ("1990", "female"), ("1990", "male"), ("1951", "male")]
    assert count_unique([{"birth_year": y, "gender": g} for y, g in people]) == 2
    report = (folder / "report.txt").read_text(encoding="utf-8")
    assert "18 of 20 patients are the only one" in report
    assert "still personal data under the GDPR" in report
    assert "compliance is not claimed" in report


def test_empty_database_is_explained(database):
    with pytest.raises(ValueError, match="no patients"):
        export_for_reuse()
