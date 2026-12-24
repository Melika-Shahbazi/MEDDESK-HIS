"""Who is logged in, what each role may do, and the audit log.

Every function that reads or changes data calls require() first. Hiding a
button is only a help for the user: the rule itself is here.
"""
from contextlib import closing
from datetime import datetime

from meddesk.config import CLINIC_TIME_ZONE
from meddesk.database import connect

# role -> what it may do. What is not listed is refused.
PERMISSIONS = {
    "reception": {"read patient", "register patient", "edit patient", "read appointments",
                  "book appointment", "cancel appointment", "save PDF", "use FHIR server", "use HL7",
                  "list doctors", "check similar names"},
    "doctor": {"read patient", "read appointments", "read notes", "write note", "save PDF",
               "read scans", "check similar names"},
    "patient": {"read patient", "read appointments"},
    "admin": {"manage users", "read audit log", "list doctors"},
}
# Commands typed in a terminal, such as the exports. Whoever can run them can
# also open the database file, so refusing something here would protect nothing.
COMMAND_LINE = {"user_id": None, "username": "command line", "role": "command line"}
PERMISSIONS["command line"] = set.union(*PERMISSIONS.values()) | {"export everything"}


# Messages arrive when nobody asked for them. This name is only for the log.
HL7_RECEIVER = {"user_id": None, "username": "HL7 receiver"}


class NotAllowed(ValueError):
    """The user has no right to do this."""


# One person at a time uses this window, so one variable is enough.
_user: dict | None = None
_open_patient: int | None = None  # to write one line per visit, not per refresh


def start_session(user: dict) -> None:
    """Remember who is working from now on. users.log_in() calls this."""
    global _user, _open_patient
    _user, _open_patient = user, None


def end_session() -> None:
    """Forget the user. From here on, everything is refused."""
    global _user, _open_patient
    _user, _open_patient = None, None


def current_user() -> dict | None:
    return _user


def may(action: str) -> bool:
    """Return True if the role allows this action. For showing or hiding buttons."""
    return _user is not None and action in PERMISSIONS[_user["role"]]


def is_own_patient(connection, user: dict, patient_id: int) -> bool:
    """Return True if this user may see this patient at all."""
    if user["role"] == "patient":
        return patient_id == user["patient_id"]
    if user["role"] == "doctor":
        return connection.execute(
            f"SELECT 1 FROM patient WHERE patient_id = :patient AND {OWN_PATIENTS}",
            {"patient": patient_id, "doctor": user["doctor_id"]}).fetchone() is not None
    return True  # reception works with all patients


# A doctor's own patients: the usual doctor, or an appointment that still counts.
OWN_PATIENTS = """(patient.doctor_id = :doctor OR EXISTS (
    SELECT 1 FROM appointment WHERE appointment.patient_id = patient.patient_id
    AND appointment.doctor_id = :doctor AND appointment.status <> 'cancelled'))"""


def require(action: str, patient_id: int | None = None) -> dict:
    """Return the user if the action is allowed. Otherwise raise NotAllowed.

    With a patient number, that patient must also be one of the user's own.
    A refusal is written in the audit log.
    """
    if _user is None:
        raise NotAllowed("Log in first.")
    with closing(connect()) as connection:
        if _user["user_id"] is not None and not connection.execute(
                "SELECT 1 FROM user WHERE user_id = ? AND active = 1",
                (_user["user_id"],)).fetchone():
            raise NotAllowed("This account was disabled. Ask an admin.")
        allowed = may(action) and (
            patient_id is None or is_own_patient(connection, _user, patient_id))
        if not allowed:
            with connection:
                record(connection, "Access refused", patient_id, action)
            # The same words for "not yours" and "does not exist".
            raise NotAllowed("You do not have access to this."
                             if patient_id is None or not may(action)
                             else f"Patient {patient_id} is not one of your patients.")
    return _user


def record(connection, action: str, patient_id: int | None = None, detail: str | None = None,
           user: dict | None = None) -> None:
    """Write one line in the audit log.

    It uses the caller's connection, so a change and its line in the log are
    saved together, or not at all. detail never holds medical values.
    """
    user = user or _user
    connection.execute(
        "INSERT INTO audit_log (at, user_id, username, action, patient_id, detail)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (datetime.now(CLINIC_TIME_ZONE).isoformat(timespec="seconds"),
         user["user_id"], user["username"], action, patient_id, detail))


def record_opened(connection, patient_id: int) -> None:
    """Record that the user opened a patient, once per visit."""
    global _open_patient
    if patient_id != _open_patient:
        record(connection, "Opened patient", patient_id)
        _open_patient = patient_id


# Actions in the log that MedDesk did not allow
REFUSED = ("Access refused", "Login refused", "Refused HL7 message")


def audit_entries(patient_id: int | None = None, user_id: int | None = None,
                  limit: int = 500, refused_only: bool = False) -> list[dict]:
    """Return the newest lines of the audit log. Only an admin may read it."""
    require("read audit log")
    query = """
        SELECT audit_log.*, COALESCE(user.full_name, audit_log.username) AS name
        FROM audit_log LEFT JOIN user USING (user_id)
        WHERE (:patient IS NULL OR audit_log.patient_id = :patient)
          AND (:user IS NULL OR audit_log.user_id = :user)
          AND (NOT :refused OR audit_log.action IN (:refused_1, :refused_2, :refused_3))
        ORDER BY entry_id DESC LIMIT :limit
    """
    with closing(connect()) as connection:
        return [dict(row) for row in connection.execute(
            query, {"patient": patient_id, "user": user_id, "limit": limit,
                    "refused": refused_only, "refused_1": REFUSED[0],
                    "refused_2": REFUSED[1], "refused_3": REFUSED[2]})]
