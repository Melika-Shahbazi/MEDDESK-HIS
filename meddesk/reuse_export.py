"""Export a pseudonymized copy of the data for reuse, such as research.

Run:  python -m meddesk.reuse_export

It writes to data/reuse/:
  patients.csv, appointments.csv   the dataset
  data_dictionary.csv              what each column means
  metadata.ttl                     a catalog record (see reuse_metadata.py)
  report.txt                       privacy notice and risk check

Pseudonymized data is still personal data under the GDPR: someone who has other
information may recognize a person. It is not anonymous data.
"""
import csv
import secrets
from collections import Counter
from contextlib import closing
from datetime import datetime
from pathlib import Path

from meddesk.access import COMMAND_LINE, record, require, start_session
from meddesk.appointments import APPOINTMENT_TYPES, PRIORITIES, STATUSES
from meddesk.config import data_folder
from meddesk.database import connect, create_tables
from meddesk.patients import ALLERGY_STATUSES, GENDERS
from meddesk.reuse_metadata import metadata_record

PRIVACY_NOTICE = (
    "This dataset is pseudonymized, not anonymous. Pseudonymized data is still "
    "personal data under the GDPR, so the GDPR still applies to it.")

# The data dictionary. It also decides which columns are exported: a column
# that is not listed here cannot reach the files.
# file -> list of (column, type, description, allowed values)
COLUMNS = {
    "patients.csv": [
        ("patient_key", "string", "Random key of the patient, new at each export", "P- and 16 characters"),
        ("birth_year", "integer", "Year of birth, without day and month", "YYYY"),
        ("gender", "string", "Administrative gender, FHIR R4 code", " | ".join(GENDERS)),
        ("allergy_status", "string", "Whether allergies were asked and found. The allergies "
         "themselves are free text, so they are left out", " | ".join(ALLERGY_STATUSES)),
    ],
    "appointments.csv": [
        ("appointment_key", "string", "Random key of the appointment, new at each export", "A- and 16 characters"),
        ("patient_key", "string", "The patient, as in patients.csv", "P- and 16 characters"),
        ("month", "string", "Month of the appointment, without day and time", "YYYY-MM"),
        ("duration_minutes", "integer", "Planned length in minutes", "1 or more"),
        ("department", "string", "Department of the doctor", "text"),
        ("appointment_type", "string", "Type of appointment", " | ".join((*APPOINTMENT_TYPES, "Other"))),
        ("status", "string", "Status, FHIR R4 code", " | ".join(STATUSES)),
        ("priority", "string", "Priority", " | ".join(PRIORITIES)),
    ],
}


def read_dataset() -> dict[str, list[dict]]:
    """Read the database and return pseudonymized rows for each file.

    The link between patient numbers and random keys exists only while this
    function runs. It is never saved.
    """
    # The queries ask only for what is needed, never for names or contacts.
    with closing(connect()) as connection:
        patient_rows = connection.execute(
            "SELECT patient_id, birth_date, gender, allergy_status FROM patient").fetchall()
        appointment_rows = connection.execute(
            """
            SELECT patient_id, start_at, end_at, department,
                   appointment_type, status, priority
            FROM appointment JOIN doctor USING (doctor_id)
            """).fetchall()

    # secrets gives keys that cannot be guessed or calculated from the number.
    keys = {row["patient_id"]: f"P-{secrets.token_hex(8)}" for row in patient_rows}

    patients = [{
        "patient_key": keys[row["patient_id"]],
        "birth_year": row["birth_date"][:4],  # YYYY-MM-DD -> YYYY
        "gender": row["gender"],
        "allergy_status": row["allergy_status"],
    } for row in patient_rows]

    appointments = []
    for row in appointment_rows:
        length = datetime.fromisoformat(row["end_at"]) - datetime.fromisoformat(row["start_at"])
        known_type = row["appointment_type"] in APPOINTMENT_TYPES
        appointments.append({
            "appointment_key": f"A-{secrets.token_hex(8)}",
            "patient_key": keys[row["patient_id"]],
            "month": row["start_at"][:7],  # YYYY-MM
            "duration_minutes": int(length.total_seconds() // 60),
            "department": row["department"],
            # An unknown type could be free text, so it is not copied.
            "appointment_type": row["appointment_type"] if known_type else "Other",
            "status": row["status"],
            "priority": row["priority"],
        })

    # Sort by random key. The original order would reveal who registered first.
    patients.sort(key=lambda row: row["patient_key"])
    appointments.sort(key=lambda row: row["appointment_key"])
    return {"patients.csv": patients, "appointments.csv": appointments}


def count_unique(patients: list[dict]) -> int:
    """Count patients who are the only one with their birth year and gender."""
    groups = Counter((row["birth_year"], row["gender"]) for row in patients)
    return sum(1 for size in groups.values() if size == 1)


def write_report(path: Path, dataset: dict[str, list[dict]]) -> None:
    """Write the privacy notice and the risk check in plain English."""
    patients, appointments = dataset["patients.csv"], dataset["appointments.csv"]
    unique = count_unique(patients)
    path.write_text(f"""\
MedDesk data reuse export. Portfolio demo with invented patients.

PRIVACY
{PRIVACY_NOTICE}

RISK CHECK
{unique} of {len(patients)} patients are the only one with their birth year and gender.
Someone who knows a patient's birth year and gender could find these rows.
{"Do not share this dataset outside a protected environment." if unique else
 "No patient is unique on these two columns, but other columns can still identify someone."}
This check covers two columns only. A series of appointments can also identify
a patient, and a department with one doctor identifies that doctor.

LEFT OUT
Names, exact birth dates, contact details, blood type, insurance, doctor names,
allergies, reasons, notes, exact appointment dates and times, MedDesk numbers.

CONTENT
{len(patients)} patients and {len(appointments)} appointments. Columns: see data_dictionary.csv.
The random keys are new at each export, and the link to the patients is not saved.

METADATA
metadata.ttl follows the structure of HealthDCAT-AP Release 9, a draft
specification. HealthDCAT-AP compliance is not claimed.
""", encoding="utf-8")


def export_for_reuse() -> Path:
    """Write the dataset and its documentation. Return the folder."""
    require("export everything")
    dataset = read_dataset()
    if not dataset["patients.csv"]:
        raise ValueError("There are no patients to export.")

    folder = data_folder() / "reuse"
    folder.mkdir(exist_ok=True)

    for file_name, rows in dataset.items():
        with open(folder / file_name, "w", newline="", encoding="utf-8") as file:
            # DictWriter raises an error if a row has a column not in COLUMNS.
            writer = csv.DictWriter(file, [column[0] for column in COLUMNS[file_name]])
            writer.writeheader()
            writer.writerows(rows)

    with open(folder / "data_dictionary.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["file", "column", "type", "description", "allowed_values"])
        for file_name, columns in COLUMNS.items():
            writer.writerows([file_name, *column] for column in columns)

    write_report(folder / "report.txt", dataset)
    metadata = metadata_record(COLUMNS, len(dataset["patients.csv"]), PRIVACY_NOTICE)
    (folder / "metadata.ttl").write_text(metadata, encoding="utf-8")
    with closing(connect()) as connection, connection:
        record(connection, "Exported data for reuse")
    return folder


if __name__ == "__main__":
    create_tables()
    start_session(COMMAND_LINE)
    try:
        print(f"Pseudonymized dataset saved in {export_for_reuse()}")
        print(PRIVACY_NOTICE)
    except ValueError as error:
        print(error)
