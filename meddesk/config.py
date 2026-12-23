"""Settings shared by the whole application."""
import os
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_FOLDER = Path(__file__).resolve().parent.parent

# All appointments take place in this time zone.
CLINIC_TIME_ZONE = ZoneInfo("Europe/Brussels")


def data_folder() -> Path:
    """Return the one folder for the database, JSON files and exports.

    It is data/ inside the project, unless MEDDESK_DATA names another folder.
    The setting is read at each call, so tests can use a temporary folder.
    """
    custom_folder = os.environ.get("MEDDESK_DATA")
    if custom_folder:
        folder = Path(custom_folder).expanduser().resolve()
    else:
        folder = PROJECT_FOLDER / "data"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def database_path() -> Path:
    """Return the path of the database file."""
    return data_folder() / "meddesk.db"


def fhir_server() -> str:
    """Return the address of the FHIR R4 server.

    The default is a public test server: everyone can read what is sent there.
    MEDDESK_FHIR_SERVER names another one.
    """
    address = os.environ.get("MEDDESK_FHIR_SERVER") or "https://hapi.fhir.org/baseR4"
    return address.rstrip("/")
