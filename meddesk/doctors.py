"""Read the doctors."""
from contextlib import closing

from meddesk.access import current_user, require
from meddesk.database import connect


def list_doctors() -> list[dict]:
    """Return all doctors, by last name."""
    require("list doctors")
    with closing(connect()) as connection:
        rows = connection.execute(
            "SELECT doctor_id, first_name || ' ' || last_name AS name, department"
            " FROM doctor ORDER BY last_name, first_name").fetchall()
    return [dict(row) for row in rows]


def own_department() -> str:
    """Return the department of the doctor who is logged in, or ""."""
    user = current_user()
    with closing(connect()) as connection:
        row = connection.execute("SELECT department FROM doctor WHERE doctor_id = ?",
                                 (user["doctor_id"] if user else None,)).fetchone()
    return row["department"] if row else ""
