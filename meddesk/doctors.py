"""Read the doctors."""
from contextlib import closing

from meddesk.access import require
from meddesk.database import connect


def list_doctors() -> list[dict]:
    """Return all doctors, by last name."""
    require("list doctors")
    with closing(connect()) as connection:
        rows = connection.execute(
            "SELECT doctor_id, first_name || ' ' || last_name AS name, department"
            " FROM doctor ORDER BY last_name, first_name").fetchall()
    return [dict(row) for row in rows]
