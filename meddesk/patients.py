"""Save and read patients."""
import unicodedata
from contextlib import closing
from datetime import date
from difflib import SequenceMatcher
from itertools import combinations

from meddesk.access import OWN_PATIENTS, current_user, record, record_opened, require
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
    """Check the data of a patient. Return {field: how to fix it}, empty if all is well.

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


def checked_values(connection, data: dict) -> dict:
    """Check the data and return {column: value to save}, or raise ValueError."""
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
    if values["doctor_id"] is not None and not connection.execute(
            "SELECT 1 FROM doctor WHERE doctor_id = ?", (values["doctor_id"],)).fetchone():
        raise ValueError(f"Doctor {values['doctor_id']} does not exist. Choose one from the list.")
    return values


def add_patient(data: dict, fhir_link: tuple[str, str] | None = None) -> int:
    """Check and save a new patient. Return the patient number.

    birth_date is a date. allergies is a list of names, used only when
    allergy_status is "recorded". Raises ValueError with a message for the
    user when something is missing or wrong.

    fhir_link is (server, id on that server) for an imported patient. Patient
    and link are saved together, or not at all.
    """
    require("register patient")
    with closing(connect()) as connection, connection:
        patient_id = insert_patient(connection, data, "from FHIR server" if fhir_link else None)
        if fhir_link is not None:
            connection.execute(
                "INSERT INTO fhir_link (server, server_id, patient_id) VALUES (?, ?, ?)",
                (*fhir_link, patient_id))
        return patient_id


def insert_patient(connection, data: dict, detail: str | None = None) -> int:
    """Save a new patient in the caller's transaction. The caller checks the role."""
    values = checked_values(connection, data)
    columns = ", ".join(values)  # fixed names from this file, never user text
    marks = ", ".join("?" for _ in values)
    # The database gives the next free number: it holds no personal data.
    cursor = connection.execute(
        f"INSERT INTO patient ({columns}) VALUES ({marks})", tuple(values.values()))
    record(connection, "Registered patient", cursor.lastrowid, detail)
    return cursor.lastrowid


def patient_data(patient: dict) -> dict:
    """Turn a saved patient back into the data of a form."""
    data = {field: patient[field] for field in KNOWN_FIELDS}
    data["birth_date"] = date.fromisoformat(patient["birth_date"])
    data["allergies"] = (patient["allergies"] or "").splitlines()
    return data


def changed_fields(patient: dict, data: dict) -> dict[str, tuple]:
    """Compare a saved patient with new data. Return {field: (before, after)}."""
    with closing(connect()) as connection:
        values = checked_values(connection, data)
    return {field: (patient[field], value) for field, value in values.items()
            if patient[field] != value}


def update_patient(patient_id: int, data: dict) -> None:
    """Check and save changes to a patient. data holds the whole form.

    The audit log gets the names of the changed fields, not their values.
    """
    require("edit patient", patient_id)
    with closing(connect()) as connection, connection:
        change_patient(connection, patient_id, data)


def change_patient(connection, patient_id: int, data: dict, detail: str = "") -> None:
    """Save changes in the caller's transaction. The caller checks the role."""
    row = connection.execute(
        "SELECT * FROM patient WHERE patient_id = ?", (patient_id,)).fetchone()
    if row is None:
        raise ValueError(f"Patient {patient_id} does not exist.")
    values = checked_values(connection, data)
    changed = [field for field, value in values.items() if row[field] != value]
    if not changed:
        return
    columns = ", ".join(f"{field} = ?" for field in changed)  # fixed names from this file
    connection.execute(f"UPDATE patient SET {columns} WHERE patient_id = ?",
                       (*(values[field] for field in changed), patient_id))
    record(connection, "Edited patient", patient_id, detail + ", ".join(changed))


def save_fhir_link(server: str, server_id: str, patient_id: int) -> None:
    """Remember which record on a server belongs to this patient."""
    require("use FHIR server", patient_id)
    with closing(connect()) as connection, connection:
        connection.execute(
            "INSERT INTO fhir_link (server, server_id, patient_id) VALUES (?, ?, ?)",
            (server, server_id, patient_id))
        record(connection, "Sent to FHIR server", patient_id, server)


def patient_for_link(server: str, server_id: str) -> int | None:
    """Return the patient number of a record on a server, or None."""
    require("use FHIR server")
    with closing(connect()) as connection:
        row = connection.execute(
            "SELECT patient_id FROM fhir_link WHERE server = ? AND server_id = ?",
            (server, server_id)).fetchone()
    return row["patient_id"] if row else None


def link_for_patient(server: str, patient_id: int) -> str | None:
    """Return the patient's id on a server, or None if not known there."""
    require("read patient", patient_id)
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
    """Return one patient, or None if the number does not exist.

    The visit is written in the audit log.
    """
    require("read patient", patient_id)
    with closing(connect()) as connection, connection:
        row = connection.execute(
            SELECT_PATIENT + " WHERE patient_id = ?", (patient_id,)).fetchone()
        if row is not None:
            record_opened(connection, patient_id)
    return dict(row) if row else None


def list_patients() -> list[dict]:
    """Return everything about all patients, in order of number. For exports."""
    require("export everything")
    with closing(connect()) as connection:
        rows = connection.execute(SELECT_PATIENT + " ORDER BY patient_id").fetchall()
    return [dict(row) for row in rows]


def search_patients(text: str = "") -> list[dict]:
    """Return the patients whose full name or number matches the text.

    Only what a list needs: number, name and birth date. A doctor gets their
    own patients, and a patient only their own record.
    """
    require("read patient")
    user = current_user()
    query, values = "SELECT patient_id, first_name, last_name, birth_date FROM patient", {}
    if user["role"] == "doctor":
        query, values = f"{query} WHERE {OWN_PATIENTS}", {"doctor": user["doctor_id"]}
    elif user["role"] == "patient":
        query, values = f"{query} WHERE patient_id = :own", {"own": user["patient_id"]}
    with closing(connect()) as connection:
        rows = connection.execute(query + " ORDER BY patient_id", values).fetchall()
    wanted = text.strip().casefold()  # casefold also handles accented capitals
    return [dict(row) for row in rows
            if wanted in f"{row['first_name']} {row['last_name']}".casefold()
            or wanted == str(row["patient_id"])]


SOUNDS = {letter: digit for digit, letters in enumerate(
    ("bfpv", "cgjkqsxz", "dt", "l", "mn", "r"), start=1) for letter in letters}


def sound(name: str) -> str:
    """Return the Soundex code of a name: names that sound alike share a code.

    Smith and Smyth both give S530. It is the first letter, then a digit for
    each group of consonants, up to four signs. Accents are ignored.
    """
    plain = unicodedata.normalize("NFD", name.casefold())
    letters = [letter for letter in plain if "a" <= letter <= "z"]
    if not letters:  # another alphabet: compare the name itself
        return name.strip().casefold()
    code, previous = letters[0].upper(), SOUNDS.get(letters[0])
    for letter in letters[1:]:
        digit = SOUNDS.get(letter)
        if digit and digit != previous:
            code += str(digit)
        if letter not in "hw":  # h and w do not separate two equal sounds
            previous = digit
    return code[:4].ljust(4, "0")


def names_alike(one: str, two: str) -> bool:
    """Return True if two names are the same, nearly the same, or sound alike."""
    one, two = one.strip().casefold(), two.strip().casefold()
    # ratio() is 1.0 for equal names and 0.0 for names with nothing in common
    return sound(one) == sound(two) or SequenceMatcher(None, one, two).ratio() >= 0.8


def look_alike(one: dict, two: dict) -> bool:
    """Return True if two people are easy to confuse: both names are alike.

    The birth date does not matter: Alma Demobirch and Alma Demobirk are easy
    to confuse at any age.
    """
    return (names_alike(one["first_name"], two["first_name"])
            and names_alike(one["last_name"], two["last_name"]))


def look_alikes(patients: list[dict]) -> set[int]:
    """Return the numbers of patients whose name is easy to confuse with another."""
    found = set()
    for field in ("first_name", "last_name"):
        groups = {}  # comparing only people who share a sound keeps it fast
        for patient in patients:
            groups.setdefault(sound(patient[field]), []).append(patient)
        for group in groups.values():
            for one, two in combinations(group, 2):
                if look_alike(one, two):
                    found |= {one["patient_id"], two["patient_id"]}
    return found


def similar_name_numbers() -> set[int]:
    """Return which of the user's own patients have a name like somebody else's.

    The comparison uses all patients in the database: the other person may
    belong to another doctor. Only numbers the user may already see are
    returned, so nothing tells who the other person is.
    """
    require("check similar names")
    with closing(connect()) as connection:
        rows = connection.execute("SELECT patient_id, first_name, last_name FROM patient").fetchall()
    own = {patient["patient_id"] for patient in search_patients()}
    return look_alikes([dict(row) for row in rows]) & own


def find_same_person(first_name: str, last_name: str, birth_date: date) -> list[int]:
    """Return numbers of patients with the same name and birth date."""
    require("register patient")
    name = f"{first_name} {last_name}".casefold()
    return [patient["patient_id"] for patient in search_patients()
            if patient["birth_date"] == birth_date.isoformat()
            and f"{patient['first_name']} {patient['last_name']}".casefold() == name]
