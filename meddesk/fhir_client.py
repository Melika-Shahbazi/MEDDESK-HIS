"""Talk to a FHIR R4 server over HTTP: check, search, read and send patients.

Every problem becomes a FhirError with a message that can be shown to the user.
"""
import re

import requests

from meddesk.config import fhir_server
from meddesk.fhir_export import patient_resource
from meddesk.fhir_validation import fhir_errors

FHIR_JSON = "application/fhir+json"
TIMEOUT_SECONDS = 10
MAX_RESULTS = 20

# The FHIR code for "test health data". It marks a record as not real.
TEST_DATA_LABEL = {"system": "http://terminology.hl7.org/CodeSystem/v3-ActReason",
                   "code": "HTEST", "display": "test health data"}


class FhirError(Exception):
    """A problem with the FHIR server, explained for the user."""


def call_server(method: str, path: str, **options) -> dict:
    """Send one request and return the FHIR resource in the answer."""
    headers = {"Accept": FHIR_JSON, **options.pop("headers", {})}
    try:
        answer = requests.request(method, f"{fhir_server()}/{path}", headers=headers,
                                  timeout=TIMEOUT_SECONDS, **options)
    except requests.Timeout as error:
        raise FhirError("The FHIR server did not answer in time. Try again in a minute.") from error
    except requests.ConnectionError as error:
        raise FhirError("Cannot reach the FHIR server. Check the internet connection, "
                        "then try again.") from error
    except requests.RequestException as error:
        raise FhirError(f"The request to the FHIR server failed: {error}") from error

    if answer.status_code in (404, 410):  # unknown or deleted
        raise FhirError("The FHIR server does not have this record. Search again.")
    if not answer.ok:
        raise FhirError(f"The FHIR server refused the request (HTTP {answer.status_code}).")
    try:
        resource = answer.json()
    except ValueError as error:
        raise FhirError("The answer of the FHIR server is not readable.") from error
    if not isinstance(resource, dict) or "resourceType" not in resource:
        raise FhirError("The answer of the FHIR server is not a FHIR resource.")
    return resource


def check_server() -> str:
    """Return the FHIR version, or raise FhirError if the server is not R4."""
    statement = call_server("GET", "metadata")
    version = str(statement.get("fhirVersion", "unknown"))
    if not version.startswith("4.0"):  # 4.0.1 is R4, 4.3 is R4B, 5.0 is R5
        raise FhirError(f"The server uses FHIR {version}. MedDesk needs R4 (4.0).")
    return version


def search_patients(name: str) -> tuple[list[dict], bool]:
    """Search by any part of a name.

    Return the patients found (at most 20), and whether the server has more.
    """
    name = name.strip()
    if not name:
        raise FhirError("Enter a name to search for.")
    bundle = call_server("GET", "Patient", params={"name": name, "_count": MAX_RESULTS})
    if bundle["resourceType"] != "Bundle":
        raise FhirError("The answer of the FHIR server is not a list of results.")
    # A search result can also contain messages, so keep only patients.
    patients = [entry["resource"] for entry in bundle.get("entry", [])
                if entry.get("resource", {}).get("resourceType") == "Patient"]
    more = any(link.get("relation") == "next" for link in bundle.get("link", []))
    return patients, more


def read_patient(server_id: str) -> dict:
    """Return one Patient by its id on the server."""
    # The FHIR rule for ids. It also keeps other characters out of the address.
    if not re.fullmatch(r"[A-Za-z0-9\-.]{1,64}", server_id):
        raise FhirError("This is not a valid FHIR id.")
    patient = call_server("GET", f"Patient/{server_id}")
    if patient["resourceType"] != "Patient" or patient.get("id") != server_id:
        raise FhirError("The FHIR server sent another record than the one requested.")
    return patient


def send_patient(patient: dict) -> str:
    """Create the patient on the server. Return the id the server gave.

    Only the Patient resource is sent: no allergies and no appointments. Use
    fhir_transfer.send_demo_patient, which checks that sending is allowed.
    """
    resource = patient_resource(patient)
    del resource["id"]  # the server chooses its own id
    resource["meta"] = {"security": [TEST_DATA_LABEL]}
    errors = fhir_errors(resource)
    if errors:
        raise FhirError("Not sent, because the record is not valid FHIR: " + "; ".join(errors))
    try:
        created = call_server("POST", "Patient", json=resource, headers={
            "Content-Type": FHIR_JSON, "Prefer": "return=representation"})
    except FhirError as error:
        # The record may have arrived before the problem, for example a timeout.
        raise FhirError(f"{error} The record may have arrived: search for the "
                        "patient on the server before you send it again.") from error
    if created["resourceType"] != "Patient" or not created.get("id"):
        raise FhirError("The server did not confirm the new record. Search for the "
                        "patient on the server before you send it again.")
    return created["id"]
