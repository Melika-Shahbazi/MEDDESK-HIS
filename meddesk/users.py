"""Accounts: passwords, login, and what an admin can do with them."""
import base64
import hashlib
import hmac
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import date

from meddesk.access import current_user, end_session, record, require, start_session
from meddesk.database import connect

ROLES = {"reception": "Reception", "doctor": "Doctor", "patient": "Patient", "admin": "Admin"}

# scrypt settings: the minimum of the OWASP Password Storage Cheat Sheet. One
# hash takes about 128 MB of memory and 0.3 seconds: nothing for one login, but
# very slow for someone who tries millions of passwords.
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 17, 8, 1

MAX_FAILURES = 5     # wrong passwords before a wait
WAIT_SECONDS = 60
FORGET_SECONDS = 15 * 60  # after this time a wrong password no longer counts

WRONG_LOGIN = "Wrong username or password."
UNKNOWN_USER = {"user_id": None, "username": "unknown username"}


def scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    # maxmem must be raised: Python refuses more than 32 MB by default.
    return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p,
                          maxmem=256 * n * r, dklen=32)


def hash_password(password: str) -> str:
    """Return the text to store: settings, salt and hash.

    The salt is random, so two people with the same password get different
    hashes. The settings are stored too, so they can be raised later.
    """
    salt = secrets.token_bytes(16)
    result = scrypt(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P)
    parts = [str(SCRYPT_N), str(SCRYPT_R), str(SCRYPT_P),
             base64.b64encode(salt).decode(), base64.b64encode(result).decode()]
    return "$".join(["scrypt", *parts])


def password_matches(password: str, stored: str) -> bool:
    """Hash the typed password in the same way, and compare."""
    _, n, r, p, salt, expected = stored.split("$")
    result = scrypt(password, base64.b64decode(salt), int(n), int(r), int(p))
    # compare_digest takes the same time wherever the first difference is.
    return hmac.compare_digest(result, base64.b64decode(expected))


def new_password() -> str:
    """Return a random password of 16 characters (96 bits)."""
    return secrets.token_urlsafe(12)


def seconds_to_wait(connection, username: str) -> int:
    """Return how long this username must wait after too many wrong passwords."""
    now = time.time()
    connection.execute("DELETE FROM failed_login WHERE failed_at < ?", (now - FORGET_SECONDS,))
    count, last = connection.execute(
        "SELECT COUNT(*), MAX(failed_at) FROM failed_login WHERE username = ?",
        (username,)).fetchone()
    return max(0, round(last + WAIT_SECONDS - now)) if count >= MAX_FAILURES else 0


def log_in(username: str, password: str) -> dict:
    """Check the password and start the session. Return the user.

    Raises ValueError with a message for the user. The message never says
    whether the username exists.
    """
    username = username.strip()
    if not username or not password:
        raise ValueError("Enter your username and your password.")
    if len(username) > 100 or len(password) > 1000:
        raise ValueError(WRONG_LOGIN)

    with closing(connect()) as connection, connection:
        wait = seconds_to_wait(connection, username)
        row = connection.execute("SELECT * FROM user WHERE username = ?", (username,)).fetchone()
    if wait:
        raise ValueError(f"Too many wrong passwords. Try again in {wait} seconds.")

    if row:
        correct = password_matches(password, row["password_hash"])
    else:
        # An unknown name also costs one hash. Otherwise the fast answer would
        # reveal that the name does not exist.
        hash_password(password)
        correct = False
    user = {key: row[key] for key in row.keys() if key != "password_hash"} if row else None

    accepted = correct and user["active"]
    with closing(connect()) as connection, connection:
        if not accepted:
            connection.execute("INSERT INTO failed_login VALUES (?, ?)", (username, time.time()))
            # Someone may type a password in the wrong field, so an unknown
            # name is not copied to the audit log.
            record(connection, "Login refused", user=user or UNKNOWN_USER)
        else:
            connection.execute("DELETE FROM failed_login WHERE username = ?", (username,))
            record(connection, "Logged in", user=user)
    if not accepted:
        raise ValueError(WRONG_LOGIN)
    start_session(user)
    return user


def log_out() -> None:
    """End the session, and write it in the audit log."""
    if current_user() is None:
        return
    with closing(connect()) as connection, connection:
        record(connection, "Logged out")
    end_session()


def users_exist() -> bool:
    """Return False on the first start, before the setup command."""
    with closing(connect()) as connection:
        return connection.execute("SELECT 1 FROM user LIMIT 1").fetchone() is not None


def list_users() -> list[dict]:
    """Return all accounts, without the password hashes."""
    require("manage users")
    with closing(connect()) as connection:
        return [dict(row) for row in connection.execute(
            "SELECT user_id, username, full_name, role, active, doctor_id, patient_id"
            " FROM user ORDER BY full_name")]


def user_errors(data: dict) -> dict[str, str]:
    """Check a new account. Return {field: how to fix it}."""
    errors = {}
    username = (data.get("username") or "").strip()
    if not 3 <= len(username) <= 30 or not username.isascii() or not username.isalnum():
        errors["username"] = "Use 3 to 30 letters or digits, without spaces."
    if not (data.get("full_name") or "").strip():
        errors["full_name"] = "Enter the full name."
    if data.get("role") not in ROLES:
        errors["role"] = f"Choose a role: {', '.join(ROLES.values())}."
    if data.get("role") == "doctor" and data.get("doctor_id") is None:
        errors["doctor_id"] = "Choose the doctor who will use this account."
    if data.get("role") == "patient":
        if data.get("patient_id") is None:
            errors["patient_id"] = "Enter the patient ID, a whole number."
        if not isinstance(data.get("birth_date"), date):
            errors["birth_date"] = "Enter the birth date as day, month, year. Example: 05 04 1990."
    return errors


def add_user(data: dict) -> str:
    """Create an account. Return its random password, which is shown only once.

    For a patient, the birth date must match the patient ID. A typing mistake
    in the number would otherwise open the record of someone else.
    """
    require("manage users")
    errors = user_errors(data)
    if errors:
        raise ValueError(" ".join(errors.values()))
    role = data["role"]
    doctor_id = data["doctor_id"] if role == "doctor" else None
    patient_id = data["patient_id"] if role == "patient" else None
    username, password = data["username"].strip(), new_password()
    hashed = hash_password(password)

    with closing(connect()) as connection, connection:
        if patient_id is not None and not connection.execute(
                "SELECT 1 FROM patient WHERE patient_id = ? AND birth_date = ?",
                (patient_id, data["birth_date"].isoformat())).fetchone():
            raise ValueError("No patient has this ID and this birth date. Check both.")
        if connection.execute("SELECT 1 FROM user WHERE username = ?", (username,)).fetchone():
            raise ValueError(f"The username {username} is taken. Choose another one.")
        try:
            connection.execute(
                "INSERT INTO user (username, full_name, role, password_hash, doctor_id, patient_id)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (username, data["full_name"].strip(), role, hashed, doctor_id, patient_id))
        except sqlite3.IntegrityError as error:  # UNIQUE or foreign key
            raise ValueError("This doctor or patient does not exist, or already "
                             "has an account.") from error
        record(connection, "Added user", patient_id, f"{username}, {role}")
    return password


def find_user(connection, user_id: int) -> dict:
    row = connection.execute("SELECT * FROM user WHERE user_id = ?", (user_id,)).fetchone()
    if row is None:
        raise ValueError(f"User {user_id} does not exist.")
    return dict(row)


def set_active(user_id: int, active: bool) -> None:
    """Disable or enable an account. It is never deleted: the audit log needs it."""
    admin = require("manage users")
    if user_id == admin["user_id"]:
        raise ValueError("You cannot disable your own account.")  # someone must stay in charge
    with closing(connect()) as connection, connection:
        user = find_user(connection, user_id)
        connection.execute("UPDATE user SET active = ? WHERE user_id = ?", (int(active), user_id))
        record(connection, "Enabled user" if active else "Disabled user", detail=user["username"])


def reset_password(user_id: int) -> str:
    """Give an account a new random password. Return it, to be shown only once."""
    require("manage users")
    password = new_password()
    hashed = hash_password(password)
    with closing(connect()) as connection, connection:
        user = find_user(connection, user_id)
        connection.execute("UPDATE user SET password_hash = ? WHERE user_id = ?", (hashed, user_id))
        connection.execute("DELETE FROM failed_login WHERE username = ?", (user["username"],))
        record(connection, "Reset password", detail=user["username"])
    return password
