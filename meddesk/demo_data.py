"""Fill the database with invented people, for demonstrations and tests.

Run:  python -m meddesk.demo_data            fill an empty database
      python -m meddesk.demo_data --reset    delete meddesk.db and start again

Every person, address and phone number here is invented. All family names
start with "Demo", emails use example.com (reserved for examples), phone
numbers and postcodes are not valid ones.
"""
import argparse
import random
from contextlib import closing
from datetime import date, datetime, time, timedelta

from meddesk.clock import clinic_timestamp
from meddesk.config import database_path
from meddesk.database import connect, create_tables

# A fixed seed makes the "random" choices the same at every run.
SEED = 400

# (first name, last name, department)
DOCTORS = [
    ("Ada", "Demoheart", "Cardiology"),
    ("Bruno", "Demonerve", "Neurology"),
    ("Clara", "Demobone", "Orthopedics"),
    ("Dario", "Demochild", "Pediatrics"),
    ("Elena", "Demofamily", "General Practice"),
]

# (first name, last name, birth date, gender, allergies)
# Allergies: None = not recorded, [] = none known, or a list.
PATIENTS = [
    # Same birth date and gender: this pair crashed the first version.
    ("Alma", "Demobirch", "1990-04-05", "female", ["Penicillin"]),
    ("Alma", "Demobirk", "1990-04-05", "female", None),
    ("Basil", "Demoriver", "1958-11-23", "male", ["Aspirin", "Latex"]),
    ("Celia", "Demostone", "1972-02-29", "female", []),
    ("Dorian", "Demofield", "2001-07-14", "other", None),
    ("Edda", "Democloud", "1945-01-09", "female", ["Iodine contrast"]),
    ("Felix", "Demolake", "2016-09-30", "male", ["Peanuts"]),
    ("Greta", "Demomeadow", "1983-12-02", "female", []),
    ("Hugo", "Demohill", "1967-06-18", "male", None),
    ("Iris", "Demoforest", "1995-03-27", "female", []),
    ("Jonas", "Demoharbor", "1979-08-08", "male", ["Sulfonamides"]),
    ("Kira", "Demovalley", "2019-05-11", "female", []),
    ("Leon", "Demobridge", "1951-10-04", "male", None),
    ("Mira", "Demogarden", "1988-01-31", "female", ["Latex"]),
    ("Nico", "Demotower", "2008-04-16", "unknown", []),
    ("Olga", "Demosummer", "1939-07-07", "female", ["Penicillin", "Codeine"]),
    ("Pavel", "Demowinter", "1992-09-19", "male", []),
    ("Quinn", "Demoautumn", "1999-11-01", "other", None),
    ("Rosa", "Demospring", "1964-05-25", "female", []),
    ("Samuel", "Demomoon", "1976-02-12", "male", None),
]

BLOOD_TYPES = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-", None]
REASONS = ["Yearly check", "Follow-up of test results", "New symptoms", "Treatment review"]
TYPES = ["Consultation", "Follow-up", "Routine Check"]

# Past appointments fall in the first period, future ones in the second.
# Both are fixed dates, so every run gives the same data.
PAST_DAYS = (date(2026, 11, 30), date(2026, 12, 18))
FUTURE_DAYS = (date(2027, 1, 4), date(2027, 1, 29))
APPOINTMENTS_PER_PERIOD = 20
VISIT_LENGTH = timedelta(minutes=30)


def free_slots(first_day: date, last_day: date) -> list[tuple[date, time]]:
    """List the hourly slots from 09:00 to 16:00, Monday to Friday."""
    slots = []
    day = first_day
    while day <= last_day:
        if day.weekday() < 5:  # 0 is Monday, 5 is Saturday
            slots.extend((day, time(hour)) for hour in range(9, 17))
        day += timedelta(days=1)
    return slots


def add_doctors(connection) -> list[int]:
    """Insert the doctors and return their IDs."""
    doctor_ids = []
    for first_name, last_name, department in DOCTORS:
        cursor = connection.execute(
            "INSERT INTO doctor (first_name, last_name, department, email)"
            " VALUES (?, ?, ?, ?)",
            (first_name, last_name, department,
             f"{first_name}.{last_name}@example.com".lower()),
        )
        doctor_ids.append(cursor.lastrowid)
    return doctor_ids


def demo_contact(number: int, first_name: str, last_name: str) -> dict:
    """Return the invented contact details of patient number 1, 2, 3..."""
    return {
        "phone": f"+00 000 00 00 {number:02}",
        "email": f"{first_name}.{last_name}@example.com".lower(),
        "address": f"{number} Example Street",
        "city": "Demo City",
        "postcode": "0000",
        "contact_name": f"Contact {last_name}",
        "contact_relation": "Relative",
        "contact_phone": f"+00 000 00 01 {number:02}",
    }


def add_patients(connection, doctor_ids: list[int], chooser: random.Random) -> list[int]:
    """Insert the patients and return their IDs."""
    patient_ids = []
    for number, person in enumerate(PATIENTS, start=1):
        first_name, last_name, birth_date, gender, allergies = person

        if allergies is None:
            allergy_status, allergy_text = "not_recorded", None
        elif not allergies:
            allergy_status, allergy_text = "none_known", None
        else:
            allergy_status, allergy_text = "recorded", "\n".join(allergies)

        values = {
            "first_name": first_name, "last_name": last_name,
            "birth_date": birth_date, "gender": gender,
            "blood_type": chooser.choice(BLOOD_TYPES),
            "insurance": "Demo Insurance",
            "doctor_id": chooser.choice(doctor_ids),
            "allergy_status": allergy_status, "allergies": allergy_text,
            **demo_contact(number, first_name, last_name),
        }
        columns = ", ".join(values)
        marks = ", ".join(f":{name}" for name in values)
        cursor = connection.execute(
            f"INSERT INTO patient ({columns}) VALUES ({marks})", values)
        patient_ids.append(cursor.lastrowid)
    return patient_ids


def add_appointments(connection, doctor_ids: list[int], patient_ids: list[int],
                     chooser: random.Random) -> None:
    """Insert past and future appointments."""
    periods = [
        (PAST_DAYS, ["fulfilled", "fulfilled", "fulfilled", "cancelled", "noshow"]),
        (FUTURE_DAYS, ["booked", "booked", "booked", "pending", "cancelled"]),
    ]
    for (first_day, last_day), statuses in periods:
        # sample() never picks a slot twice, so nobody is double-booked.
        slots = chooser.sample(free_slots(first_day, last_day), APPOINTMENTS_PER_PERIOD)
        for day, start in sorted(slots):
            end = (datetime.combine(day, start) + VISIT_LENGTH).time()
            connection.execute(
                """
                INSERT INTO appointment (
                    patient_id, doctor_id, status, priority,
                    appointment_type, start_at, end_at, reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (chooser.choice(patient_ids), chooser.choice(doctor_ids),
                 chooser.choice(statuses),
                 chooser.choice(["routine", "routine", "routine", "urgent"]),
                 chooser.choice(TYPES),
                 clinic_timestamp(day, start), clinic_timestamp(day, end),
                 chooser.choice(REASONS)),
            )


def is_demo_patient(patient: dict) -> bool:
    """Return True only for an invented person whose details are all unchanged.

    Only they may be sent to a public server. Someone could have typed a real
    phone number in a demo patient, so the contact details must match too.
    """
    for number, (first, last, birth_date, gender, _) in enumerate(PATIENTS, start=1):
        invented = {"first_name": first, "last_name": last, "birth_date": birth_date,
                    "gender": gender, **demo_contact(number, first, last)}
        if all(patient[field] == value for field, value in invented.items()):
            return True
    return False


def load_demo_data(reset: bool = False) -> bool:
    """Add the demo data. Return False if the database already holds data."""
    if reset:
        database_path().unlink(missing_ok=True)
    create_tables()

    chooser = random.Random(SEED)
    with closing(connect()) as connection:
        for table in ("doctor", "patient", "appointment"):
            if connection.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
                return False
        # "with connection" saves everything together, or nothing on an error.
        with connection:
            doctor_ids = add_doctors(connection)
            patient_ids = add_patients(connection, doctor_ids, chooser)
            add_appointments(connection, doctor_ids, patient_ids, chooser)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Load invented demo data.")
    parser.add_argument("--reset", action="store_true",
                        help="delete everything in meddesk.db first")
    options = parser.parse_args()

    if load_demo_data(reset=options.reset):
        print(f"Demo data loaded: {database_path()}")
        print(f"{len(DOCTORS)} doctors, {len(PATIENTS)} patients, "
              f"{2 * APPOINTMENTS_PER_PERIOD} appointments. All invented.")
        print("Next, create the demo accounts: python -m meddesk.demo_users")
        print("And the invented scans: python -m meddesk.demo_scans")
    else:
        print("The database already holds data, so nothing was changed.")
        print("To delete it and start again, add --reset.")


if __name__ == "__main__":
    main()
