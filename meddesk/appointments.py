"""Save and read appointments."""
from contextlib import closing
from datetime import date, time

from meddesk.clock import clinic_period
from meddesk.database import connect

# FHIR code -> text shown on screen
STATUSES = {
    "pending": "Pending",
    "booked": "Booked",
    "fulfilled": "Completed",
    "cancelled": "Cancelled",
    "noshow": "Did not come",
}
PRIORITIES = {"routine": "Routine", "urgent": "Urgent", "emergency": "Emergency"}
APPOINTMENT_TYPES = ("Consultation", "Follow-up", "Emergency", "Routine Check")


def add_appointment(patient_id: int, doctor_id: int, day: date, start: time,
                    minutes: int, appointment_type: str, status: str = "booked",
                    priority: str = "routine", reason: str = "", notes: str = "") -> int:
    """Check and save an appointment. Return its number.

    Raises ValueError with a message for the user when something is wrong.
    """
    if minutes <= 0:
        raise ValueError("The appointment must last at least 1 minute.")
    if appointment_type not in APPOINTMENT_TYPES:
        raise ValueError(f"Choose the type of appointment: {', '.join(APPOINTMENT_TYPES)}.")
    if status not in STATUSES:
        raise ValueError(f"Choose a status: {', '.join(STATUSES.values())}.")
    if priority not in PRIORITIES:
        raise ValueError(f"Choose a priority: {', '.join(PRIORITIES.values())}.")
    start_at, end_at = clinic_period(day, start, minutes)

    with closing(connect()) as connection, connection:
        # The foreign keys would refuse these too, but without saying which
        # one is missing. This gives the user a clear message.
        if not connection.execute(
                "SELECT 1 FROM patient WHERE patient_id = ?", (patient_id,)).fetchone():
            raise ValueError(f"Patient {patient_id} does not exist. Register the patient first.")
        if not connection.execute(
                "SELECT 1 FROM doctor WHERE doctor_id = ?", (doctor_id,)).fetchone():
            raise ValueError(f"Doctor {doctor_id} does not exist. Choose one from the list.")

        cursor = connection.execute(
            """
            INSERT INTO appointment (
                patient_id, doctor_id, status, priority, appointment_type,
                start_at, end_at, reason, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (patient_id, doctor_id, status, priority, appointment_type,
             start_at, end_at, reason.strip() or None, notes.strip() or None))
        return cursor.lastrowid


def list_appointments(patient_id: int | None = None) -> list[dict]:
    """Return appointments with names, earliest first.

    Give a patient number to get only that patient's appointments.
    """
    query = """
        SELECT appointment.*,
               patient.first_name || ' ' || patient.last_name AS patient_name,
               doctor.first_name || ' ' || doctor.last_name AS doctor_name,
               doctor.department
        FROM appointment
        JOIN patient USING (patient_id)
        JOIN doctor ON doctor.doctor_id = appointment.doctor_id
    """
    values = ()
    if patient_id is not None:
        query += " WHERE appointment.patient_id = ?"
        values = (patient_id,)
    # datetime() converts to UTC, so the order is right across clock changes.
    query += " ORDER BY datetime(start_at), appointment_id"
    with closing(connect()) as connection:
        return [dict(row) for row in connection.execute(query, values)]
