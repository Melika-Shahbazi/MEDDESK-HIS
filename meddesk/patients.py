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


def required_text(data: dict, field: str, label: str) -> str:
    """Return the trimmed value, or explain that it is missing."""
    value = (data.get(field) or "").strip()
    if not value:
        raise ValueError(f"Enter the {label}.")
    return value


def add_patient(data: dict) -> int:
    """Check and save a new patient. Return the patient number.

    birth_date is a date. allergies is a list of names, used only when
    allergy_status is "recorded". Raises ValueError with a message for the
    user when something is missing or wrong.
    """
    unknown = set(data) - KNOWN_FIELDS
    if unknown:  # a typing mistake in the code must not lose data silently
        raise ValueError(f"Unknown patient fields: {', '.join(sorted(unknown))}")

    values = {field: (data.get(field) or "").strip() or None for field in OPTIONAL_FIELDS}
    values["first_name"] = required_text(data, "first_name", "first name")
    values["last_name"] = required_text(data, "last_name", "last name")

    birth_date = data.get("birth_date")
    if not isinstance(birth_date, date):
        raise ValueError("Enter the birth date.")
    if birth_date > clinic_today():
        raise ValueError("The birth date is in the future. Check the year.")
    values["birth_date"] = birth_date.isoformat()

    values["gender"] = data.get("gender")
    if values["gender"] not in GENDERS:
        raise ValueError(f"Choose a gender: {', '.join(GENDERS.values())}.")

    status = data.get("allergy_status", "not_recorded")
    names = [name.strip() for name in data.get("allergies") or [] if name.strip()]
    if status not in ALLERGY_STATUSES:
        raise ValueError(f"Choose one: {', '.join(ALLERGY_STATUSES.values())}.")
    if status == "recorded" and not names:
        raise ValueError("Enter at least one allergy, or choose another allergy status.")
    if status != "recorded" and names:
        raise ValueError("Allergies are listed, so the status must be 'Allergies recorded'.")
    values["allergy_status"] = status
    values["allergies"] = "\n".join(names) or None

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
        return cursor.lastrowid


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
