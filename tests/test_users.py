"""Bug 7: passwords are hashed, random, and slow to guess."""
from contextlib import closing
from datetime import date

import pytest

from meddesk import users
from meddesk.access import COMMAND_LINE, audit_entries, current_user, start_session
from meddesk.database import connect
from meddesk.users import (WRONG_LOGIN, add_user, hash_password, list_users, log_in, log_out,
                           password_matches, reset_password, set_active)


def test_hash_has_a_salt_and_hides_the_password():
    first, second = hash_password("Correct horse"), hash_password("Correct horse")
    assert first != second and "Correct" not in first
    assert password_matches("Correct horse", first) and password_matches("Correct horse", second)
    assert not password_matches("correct horse", first)


def test_real_settings_follow_the_owasp_minimum(monkeypatch):
    monkeypatch.undo()  # the other tests use a fast hash
    stored = hash_password("test")
    assert stored.startswith("scrypt$131072$8$1$")
    assert password_matches("test", stored)


def test_no_password_is_readable_in_the_database(people, temporary_data_folder):
    content = (temporary_data_folder / "meddesk.db").read_bytes()
    assert len(set(people.values())) == 4
    for password in people.values():
        assert len(password) == 16 and password.encode() not in content


def test_login_and_logout(people):
    assert log_in(" ADA ", people["ada"])["role"] == "doctor"
    assert "password_hash" not in current_user()
    log_out()
    assert current_user() is None
    start_session(COMMAND_LINE)
    assert [entry["action"] for entry in audit_entries()[:2]] == ["Logged out", "Logged in"]


def test_wrong_name_and_wrong_password_get_the_same_answer(people):
    for name, password in [("ada", "wrong"), ("nobody", "wrong"), ("ada", people["alma"])]:
        with pytest.raises(ValueError, match=WRONG_LOGIN):
            log_in(name, password)
    start_session(COMMAND_LINE)
    # The unknown name is not copied: it could be a password in the wrong field.
    assert [entry["username"] for entry in audit_entries()[:3]] == [
        "ada", "unknown username", "ada"]


def test_known_and_unknown_names_cost_one_hash_each(people, monkeypatch):
    calls = []
    real = users.scrypt
    monkeypatch.setattr(users, "scrypt", lambda *args: calls.append(1) or real(*args))
    for name in ("ada", "nobody"):
        calls.clear()
        with pytest.raises(ValueError):
            log_in(name, "wrong")
        assert len(calls) == 1


@pytest.mark.parametrize("name", ["ada", "nobody"])
def test_a_wait_after_five_wrong_passwords(people, monkeypatch, name):
    now = [1_800_000_000.0]
    monkeypatch.setattr(users.time, "time", lambda: now[0])
    for _ in range(5):
        with pytest.raises(ValueError, match=WRONG_LOGIN):
            log_in(name, "wrong")
    now[0] += 20
    with pytest.raises(ValueError, match="Try again in 40 seconds"):
        log_in(name.upper(), people["ada"])  # even with the right password
    assert log_in("reception", people["reception"])  # others can work
    now[0] += 41
    if name == "ada":
        assert log_in("ada", people["ada"])
        with pytest.raises(ValueError, match=WRONG_LOGIN):
            log_in("ada", "wrong")  # the count started again


def test_disabled_account_cannot_log_in(people):
    ada = next(user for user in list_users() if user["username"] == "ada")
    set_active(ada["user_id"], False)
    with pytest.raises(ValueError, match=WRONG_LOGIN):
        log_in("ada", people["ada"])
    set_active(ada["user_id"], True)
    assert log_in("ada", people["ada"])


def test_disabling_stops_a_session_that_is_open(people):
    from meddesk.patients import search_patients
    log_in("reception", people["reception"])
    with closing(connect()) as connection, connection:
        connection.execute("UPDATE user SET active = 0 WHERE username = 'reception'")
    with pytest.raises(ValueError, match="disabled"):
        search_patients()


def test_reset_password_replaces_the_old_one(people):
    ada = next(user for user in list_users() if user["username"] == "ada")
    new = reset_password(ada["user_id"])
    with pytest.raises(ValueError):
        log_in("ada", people["ada"])
    assert log_in("ada", new)


def test_admin_cannot_disable_their_own_account(people):
    admin = log_in("admin", people["admin"])
    with pytest.raises(ValueError, match="your own"):
        set_active(admin["user_id"], False)


NEW = {"username": "basil", "full_name": "Basil Demoriver", "role": "patient",
       "patient_id": 3, "birth_date": date(1958, 11, 23)}


@pytest.mark.parametrize("change, message", [
    ({"birth_date": date(1958, 11, 24)}, "No patient has this ID and this birth date"),
    ({"patient_id": 999}, "No patient has this ID"),
    ({"patient_id": 1, "birth_date": date(1990, 4, 5)}, "already has an account"),
    ({"username": "Ada"}, "taken"),
    ({"username": "a b"}, "3 to 30 letters"),
    ({"role": "boss"}, "Choose a role"),
    ({"role": "doctor"}, "Choose the doctor"),
])
def test_wrong_accounts_are_refused(people, change, message):
    with pytest.raises(ValueError, match=message):
        add_user({**NEW, **change})
    assert len(list_users()) == 4


def test_new_account_works(people):
    password = add_user(NEW)
    assert log_in("basil", password)["patient_id"] == 3
