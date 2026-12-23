"""Shared test setup."""
from contextlib import closing

import pytest

from meddesk.database import connect, create_tables


@pytest.fixture(autouse=True)
def temporary_data_folder(tmp_path, monkeypatch):
    """Give every test its own empty data folder, never the real one."""
    monkeypatch.setenv("MEDDESK_DATA", str(tmp_path))
    return tmp_path


@pytest.fixture
def database():
    """An open connection to a new database with empty tables."""
    create_tables()
    with closing(connect()) as connection:
        yield connection
