"""Shared test setup."""
import socket
from contextlib import closing

import pytest

from meddesk import demo_scans, users
from meddesk.access import COMMAND_LINE, end_session, start_session
from meddesk.database import connect, create_tables
from meddesk.demo_data import load_demo_data
from meddesk.demo_users import create_demo_users
from tests.fake_fhir_server import FakeFhirServer


@pytest.fixture(autouse=True)
def temporary_data_folder(tmp_path, monkeypatch):
    """Give every test its own empty data folder, never the real one."""
    monkeypatch.setenv("MEDDESK_DATA", str(tmp_path))
    return tmp_path


@pytest.fixture(autouse=True)
def hl7_ports(monkeypatch):
    """A free port for HL7, so that tests never talk to a running MedDesk."""
    with socket.create_server(("127.0.0.1", 0)) as free:
        port = free.getsockname()[1]
    monkeypatch.setenv("MEDDESK_HL7_PORT", str(port))
    monkeypatch.delenv("MEDDESK_HL7_SEND_TO", raising=False)
    return port


@pytest.fixture(autouse=True)
def session(monkeypatch):
    """Every test starts with the rights of the command line, and fast hashes.

    Tests about roles log in as someone else.
    """
    monkeypatch.setattr(users, "SCRYPT_N", 2 ** 4)
    start_session(COMMAND_LINE)
    yield
    end_session()


@pytest.fixture
def people():
    """Demo data with one account per role. Returns {username: password}."""
    load_demo_data()
    return create_demo_users()


CALCULATED = {}  # the phantom slices, calculated once for all tests


@pytest.fixture
def scans(people, monkeypatch):
    """The demo accounts and the three demo scans. Returns {username: password}."""
    calculate = demo_scans.slice_file

    def slice_file(patient, name, body_part, taken_on, number, noise):
        if (name, number) not in CALCULATED:
            CALCULATED[name, number] = calculate(patient, name, body_part, taken_on, number, noise)
        return CALCULATED[name, number]

    monkeypatch.setattr(demo_scans, "slice_file", slice_file)
    assert demo_scans.create_demo_scans() == 3
    return people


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
