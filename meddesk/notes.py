"""Clinical notes: written and read by the patient's own doctors only."""
from contextlib import closing
from datetime import datetime

from meddesk.access import NotAllowed, record, require
from meddesk.config import CLINIC_TIME_ZONE
from meddesk.database import connect


def add_note(patient_id: int, text: str) -> int:
    """Save a note signed by the doctor who is logged in. Return its number."""
    user = require("write note", patient_id)
    if user.get("doctor_id") is None:
        raise NotAllowed("Only a doctor can write a note.")
    if not text.strip():
        raise ValueError("Write the note first.")
    with closing(connect()) as connection, connection:
        cursor = connection.execute(
            "INSERT INTO clinical_note (patient_id, doctor_id, written_at, text)"
            " VALUES (?, ?, ?, ?)",
            (patient_id, user["doctor_id"],
             datetime.now(CLINIC_TIME_ZONE).isoformat(timespec="seconds"), text.strip()))
        record(connection, "Added clinical note", patient_id)
        return cursor.lastrowid


def list_notes(patient_id: int) -> list[dict]:
    """Return the notes about a patient, newest first."""
    require("read notes", patient_id)
    with closing(connect()) as connection:
        return [dict(row) for row in connection.execute(
            """
            SELECT clinical_note.*, doctor.first_name || ' ' || doctor.last_name AS doctor_name,
                   doctor.department
            FROM clinical_note JOIN doctor USING (doctor_id)
            WHERE patient_id = ? ORDER BY note_id DESC
            """, (patient_id,))]
