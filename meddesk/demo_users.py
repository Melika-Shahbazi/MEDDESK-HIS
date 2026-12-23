"""Create one invented account per role, for demonstrations.

Run:  python -m meddesk.demo_users            create the accounts
      python -m meddesk.demo_users --reset    give them new passwords

The passwords are random and shown once. They are not in the code or in the
database, so nobody can look them up later.
"""
import argparse
from contextlib import closing
from datetime import date

from meddesk.access import COMMAND_LINE, start_session
from meddesk.database import connect, create_tables
from meddesk.users import ROLES, add_user, list_users, reset_password

# (username, full name, role)
DEMO_USERS = [
    ("reception", "Rita Demodesk", "reception"),
    ("ada", "Ada Demoheart", "doctor"),
    ("alma", "Alma Demobirch", "patient"),
    ("admin", "Max Demoadmin", "admin"),
]


def find_by_name(table: str, full_name: str) -> dict | None:
    """Find the demo doctor or patient that an account belongs to."""
    with closing(connect()) as connection:
        row = connection.execute(  # table is a fixed word from this file
            f"SELECT * FROM {table} WHERE first_name || ' ' || last_name = ?",
            (full_name,)).fetchone()
    return dict(row) if row else None


def create_demo_users(reset: bool = False) -> dict[str, str]:
    """Create the missing accounts. Return {username: password} of what changed."""
    existing = {user["username"]: user["user_id"] for user in list_users()}
    passwords = {}
    for username, full_name, role in DEMO_USERS:
        if username in existing:
            if reset:
                passwords[username] = reset_password(existing[username])
            continue
        data = {"username": username, "full_name": full_name, "role": role}
        if role in ("doctor", "patient"):
            person = find_by_name(role, full_name)
            if person is None:
                raise ValueError("Add the demo people first: python -m meddesk.demo_data")
            data[f"{role}_id"] = person[f"{role}_id"]
            if role == "patient":
                data["birth_date"] = date.fromisoformat(person["birth_date"])
        passwords[username] = add_user(data)
    return passwords


def main() -> None:
    parser = argparse.ArgumentParser(description="Create invented demo accounts.")
    parser.add_argument("--reset", action="store_true", help="give them new passwords")
    options = parser.parse_args()

    create_tables()
    start_session(COMMAND_LINE)
    try:
        passwords = create_demo_users(options.reset)
    except ValueError as error:
        raise SystemExit(str(error))
    if not passwords:
        print("The demo accounts already exist. For new passwords, add --reset.")
        return
    print("Write these down. They are shown only once.\n")
    print(f"{'Role':<12}{'Username':<12}Password")
    for username, _, role in DEMO_USERS:
        if username in passwords:
            print(f"{ROLES[role]:<12}{username:<12}{passwords[username]}")


if __name__ == "__main__":
    main()
