"""Save and read patients."""
from contextlib import closing
from datetime import date

from meddesk.clock import clinic_today
from meddesk.database import connect

# FHIR code -> text shown on screen
GENDERS = {
    "male": "Male",
    "female": "Female",
    "other": "Other",
    "unknown": "Unknown or prefer not to say",
}
ALLERGY_STATUSES = {
    "not_recorded": "Allergies not recorded",
    "none_known": "No known allergies",
    "recorded": "Allergies recorded",
}

# Columns a form may leave empty. They are saved as NULL, not as "".
OPTIONAL_FIELDS = (
    "blood_type", "phone", "email", "address", "city", "postcode",
    "insurance", "notes", "contact_name", "contact_relation", "contact_phone",
)
KNOWN_FIELDS = {"first_name", "last_name", "birth_date", "gender", "doctor_id",
                "allergy_status", "allergies", *OPTIONAL_FIELDS}


def allergy_names(data: dict) -> list[str]:
    """Return the allergies without empty lines or spaces around them."""
    return [name.strip() for name in data.get("allergies") or [] if name.strip()]


def allergy_summary(patient: dict) -> str:
    """Return the allergies in words. Never empty, and never just "None"."""
    if patient["allergy_status"] == "recorded":
        return "Allergies: " + ", ".join(patient["allergies"].splitlines())
    return ALLERGY_STATUSES[patient["allergy_status"]]


def patient_errors(data: dict) -> dict[str, str]:
    """Check a new patient. Return {field: how to fix it}, empty if all is well.

    A form can show each message next to its field.
    """
    errors = {}
    if not (data.get("first_name") or "").strip():
        errors["first_name"] = "Enter the first name."
    if not (data.get("last_name") or "").strip():
        errors["last_name"] = "Enter the last name."

    birth_date = data.get("birth_date")
    if not isinstance(birth_date, date):
        errors["birth_date"] = "Enter the birth date as day, month, year. Example: 05 04 1990."
    elif birth_date > clinic_today():
        errors["birth_date"] = "The birth date is in the future. Check the year."
    elif birth_date.year < 1900:
        errors["birth_date"] = "The birth date is before 1900. Check the year."

    if data.get("gender") not in GENDERS:
        errors["gender"] = f"Choose a gender: {', '.join(GENDERS.values())}."

    status, names = data.get("allergy_status", "not_recorded"), allergy_names(data)
    if status not in ALLERGY_STATUSES:
        errors["allergies"] = f"Choose one: {', '.join(ALLERGY_STATUSES.values())}."
    elif status == "recorded" and not names:
        errors["allergies"] = "Enter at least one allergy, or choose another allergy status."
    elif status != "recorded" and names:
        errors["allergies"] = "Allergies are listed, so the status must be 'Allergies recorded'."
    return errors


def add_patient(data: dict, fhir_link: tuple[str, str] | None = None) -> int:
    """Check and save a new patient. Return the patient number.

    birth_date is a date. allergies is a list of names, used only when
    allergy_status is "recorded". Raises ValueError with a message for the
    user when something is missing or wrong.

    fhir_link is (server, id on that server) for an imported patient. Patient
    and link are saved together, or not at all.
    """
    unknown = set(data) - KNOWN_FIELDS
    if unknown:  # a typing mistake in the code must not lose data silently
        raise ValueError(f"Unknown patient fields: {', '.join(sorted(unknown))}")

    errors = patient_errors(data)
    if errors:
        raise ValueError(" ".join(errors.values()))

    values = {field: (data.get(field) or "").strip() or None for field in OPTIONAL_FIELDS}
    values["first_name"] = data["first_name"].strip()
    values["last_name"] = data["last_name"].strip()
    values["birth_date"] = data["birth_date"].isoformat()
    values["gender"] = data["gender"]
    values["allergy_status"] = data.get("allergy_status", "not_recorded")
    values["allergies"] = "\n".join(allergy_names(data)) or None
    values["doctor_id"] = data.get("doctor_id")

    columns = ", ".join(values)  # fixed names from this file, never user text
    marks = ", ".join("?" for _ in values)
    with closing(connect()) as connection, connection:
        doctor_id = values["doctor_id"]
        if doctor_id is not None and not connection.execute(
                "SELECT 1 FROM doctor WHERE doctor_id = ?", (doctor_id,)).fetchone():
            raise ValueError(f"Doctor {doctor_id} does not exist. Choose one from the list.")
        # The database gives the next free number: it holds no personal data.
        cursor = connection.execute(
            f"INSERT INTO patient ({columns}) VALUES ({marks})", tuple(values.values()))
        if fhir_link is not None:
            connection.execute(
                "INSERT INTO fhir_link (server, server_id, patient_id) VALUES (?, ?, ?)",
                (*fhir_link, cursor.lastrowid))
        return cursor.lastrowid


def save_fhir_link(server: str, server_id: str, patient_id: int) -> None:
    """Remember which record on a server belongs to this patient."""
    with closing(connect()) as connection, connection:
        connection.execute(
            "INSERT INTO fhir_link (server, server_id, patient_id) VALUES (?, ?, ?)",
            (server, server_id, patient_id))


def patient_for_link(server: str, server_id: str) -> int | None:
    """Return the patient number of a record on a server, or None."""
    with closing(connect()) as connection:
        row = connection.execute(
            "SELECT patient_id FROM fhir_link WHERE server = ? AND server_id = ?",
            (server, server_id)).fetchone()
    return row["patient_id"] if row else None


def link_for_patient(server: str, patient_id: int) -> str | None:
    """Return the patient's id on a server, or None if not known there."""
    with closing(connect()) as connection:
        row = connection.execute(
            "SELECT server_id FROM fhir_link WHERE server = ? AND patient_id = ?",
            (server, patient_id)).fetchone()
    return row["server_id"] if row else None


# Every read adds the name of the patient's usual doctor.
SELECT_PATIENT = """
    SELECT patient.*, doctor.first_name || ' ' || doctor.last_name AS doctor_name
    FROM patient LEFT JOIN doctor USING (doctor_id)
"""


def get_patient(patient_id: int) -> dict | None:
    """Return one patient, or None if the number does not exist."""
    with closing(connect()) as connection:
        row = connection.execute(
            SELECT_PATIENT + " WHERE patient_id = ?", (patient_id,)).fetchone()
    return dict(row) if row else None


def list_patients() -> list[dict]:
    """Return all patients in order of number."""
    with closing(connect()) as connection:
        rows = connection.execute(SELECT_PATIENT + " ORDER BY patient_id").fetchall()
    return [dict(row) for row in rows]


def search_patients(text: str) -> list[dict]:
    """Return patients whose full name or number contains the text."""
    wanted = text.strip().casefold()  # casefold also handles accented capitals
    return [patient for patient in list_patients()
            if wanted in f"{patient['first_name']} {patient['last_name']}".casefold()
            or wanted == str(patient["patient_id"])]


def find_same_person(first_name: str, last_name: str, birth_date: date) -> list[int]:
    """Return numbers of patients with the same name and birth date."""
    name = f"{first_name} {last_name}".casefold()
    return [patient["patient_id"] for patient in list_patients()
            if patient["birth_date"] == birth_date.isoformat()
            and f"{patient['first_name']} {patient['last_name']}".casefold() == name]
