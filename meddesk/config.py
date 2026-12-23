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


def hl7_port() -> int:
    """Return the port where MedDesk receives HL7 messages. 2575 is the usual one."""
    return int(os.environ.get("MEDDESK_HL7_PORT") or 2575)


def hl7_destination() -> tuple[str, int]:
    """Return the host and port that HL7 messages are sent to.

    The default is MedDesk's own receiver, so the demo works on one computer.
    MEDDESK_HL7_SEND_TO names another one, such as 192.0.2.10:2575.
    """
    address = os.environ.get("MEDDESK_HL7_SEND_TO")
    if not address:
        return "127.0.0.1", hl7_port()
    host, _, port = address.rpartition(":")
    return host, int(port)
