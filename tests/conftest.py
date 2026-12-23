"""Shared test setup."""
from contextlib import closing

import pytest

from meddesk.database import connect, create_tables
from tests.fake_fhir_server import FakeFhirServer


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


@pytest.fixture(autouse=True)
def server(monkeypatch):
    """A fake FHIR server. It is used in every test, so none can reach the real one."""
    fake = FakeFhirServer()
    monkeypatch.setenv("MEDDESK_FHIR_SERVER", fake.address)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield fake
    fake.close()
