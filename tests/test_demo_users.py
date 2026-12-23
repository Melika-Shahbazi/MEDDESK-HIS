"""The setup command creates accounts without any password in the code."""
import sys

import pytest

from meddesk import demo_users
from meddesk.demo_data import load_demo_data
from meddesk.users import list_users, log_in


def run(monkeypatch, *options):
    monkeypatch.setattr(sys, "argv", ["demo_users", *options])
    demo_users.main()


def test_passwords_are_shown_once(monkeypatch, capsys):
    load_demo_data()
    run(monkeypatch)
    lines = [line.split() for line in capsys.readouterr().out.splitlines()[-4:]]
    assert [line[1] for line in lines] == ["reception", "ada", "alma", "admin"]
    old = lines[0][2]
    assert log_in("reception", old)
    run(monkeypatch)
    assert "already exist" in capsys.readouterr().out
    run(monkeypatch, "--reset")
    with pytest.raises(ValueError):
        log_in("reception", old)


def test_without_demo_people_it_says_what_to_do(monkeypatch):
    with pytest.raises(SystemExit, match="meddesk.demo_data"):
        run(monkeypatch)
    # Accounts that need nobody else may exist; a second run completes them.
    load_demo_data()
    run(monkeypatch)
    assert len(list_users()) == 4
