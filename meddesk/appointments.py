"""Save and read appointments."""
from contextlib import closing
from datetime import date, datetime, time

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


OPEN_STATUSES = ("pending", "booked")  # these can still be cancelled


class DoubleBooking(ValueError):
    """The doctor already has an appointment at that time."""


def add_appointment(patient_id: int, doctor_id: int, day: date, start: time,
                    minutes: int, appointment_type: str, status: str = "booked",
                    priority: str = "routine", reason: str = "", notes: str = "") -> int:
    """Check and save an appointment. Return its number.

    Raises ValueError with a message for the user when something is wrong, or
    DoubleBooking when the doctor is not free.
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

        # The database refuses this too. Here the message can say when.
        if status not in ("cancelled", "noshow"):
            taken = connection.execute(
                """
                SELECT start_at, end_at FROM appointment
                WHERE doctor_id = ? AND status NOT IN ('cancelled', 'noshow')
                  AND datetime(start_at) < datetime(?) AND datetime(end_at) > datetime(?)
                """, (doctor_id, end_at, start_at)).fetchone()
            if taken:
                busy_from, busy_to = (datetime.fromisoformat(moment) for moment in taken)
                raise DoubleBooking(
                    f"The doctor is busy from {busy_from:%H:%M} to {busy_to:%H:%M}. "
                    "Choose another time.")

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


def cancel_appointment(appointment_id: int) -> None:
    """Cancel an appointment. It stays in the record, with another status."""
    with closing(connect()) as connection, connection:
        row = connection.execute("SELECT status FROM appointment WHERE appointment_id = ?",
                                 (appointment_id,)).fetchone()
        if row is None:
            raise ValueError(f"Appointment {appointment_id} does not exist.")
        if row["status"] not in OPEN_STATUSES:
            raise ValueError("Only a booked or pending appointment can be cancelled. "
                             f"This one is: {STATUSES[row['status']]}.")
        connection.execute("UPDATE appointment SET status = 'cancelled' WHERE appointment_id = ?",
                           (appointment_id,))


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
