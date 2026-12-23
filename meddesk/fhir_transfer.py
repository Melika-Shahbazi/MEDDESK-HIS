"""Rules for moving patients between MedDesk and a FHIR server."""
from datetime import date

from meddesk import fhir_client
from meddesk.access import require
from meddesk.config import fhir_server
from meddesk.demo_data import is_demo_patient
from meddesk.fhir_validation import fhir_errors
from meddesk.patients import (add_patient, get_patient, link_for_patient,
                              patient_for_link, save_fhir_link)


def search_server(name: str) -> tuple[list[dict], bool]:
    """Check that the server speaks FHIR R4, then search."""
    require("use FHIR server")
    fhir_client.check_server()
    return fhir_client.search_patients(name)


def read_from_server(server_id: str) -> dict:
    """Read one patient again, so that the newest version is imported."""
    require("use FHIR server")
    return fhir_client.read_patient(server_id)


def best_name(resource: dict) -> dict:
    """Return the official name, or else the first one."""
    names = resource.get("name") or [{}]
    return next((name for name in names if name.get("use") == "official"), names[0])


def summary(resource: dict) -> dict:
    """Return name, birth date and gender as text, for a list of results."""
    name = best_name(resource)
    full_name = " ".join([*name.get("given", []), name.get("family", "")]).strip()
    return {"id": resource.get("id", ""),
            "name": full_name or name.get("text") or "No name",
            "birth_date": resource.get("birthDate", ""),
            "gender": resource.get("gender", "unknown")}


def patient_from_fhir(resource: dict) -> dict:
    """Turn a FHIR Patient into data for patients.add_patient().

    Raises ValueError if the record is unsafe or incomplete.
    """
    errors = fhir_errors(resource)
    if errors:
        raise ValueError(f"This record is not valid FHIR R4: {errors[0]}")
    # These fields change the meaning of the record, so they cannot be ignored.
    if resource.get("active") is False:
        raise ValueError("The server marks this record as not in use.")
    if resource.get("deceasedBoolean") or resource.get("deceasedDateTime"):
        raise ValueError("The server says this patient has died.")
    if any(link["type"] == "replaced-by" for link in resource.get("link", [])):
        raise ValueError("The server says another record replaces this one.")
    if resource.get("implicitRules") or resource.get("modifierExtension"):
        raise ValueError("This record has special rules that MedDesk does not know.")

    name = best_name(resource)
    if not name.get("given") or not name.get("family"):
        raise ValueError("This record has no separate first and last name.")
    try:
        birth_date = date.fromisoformat(resource.get("birthDate", ""))
    except ValueError as error:  # FHIR also allows only a year, or year and month
        raise ValueError("This record has no complete birth date.") from error

    def telecom(entries: list, system: str) -> str | None:
        return next((entry.get("value") for entry in entries
                     if entry.get("system") == system), None)

    address = (resource.get("address") or [{}])[0]
    contact = (resource.get("contact") or [{}])[0]
    contact_name = contact.get("name", {})
    relation = (contact.get("relationship") or [{}])[0]
    return {
        "first_name": " ".join(name["given"]),
        "last_name": name["family"],
        "birth_date": birth_date,
        "gender": resource.get("gender", "unknown"),
        "phone": telecom(resource.get("telecom", []), "phone"),
        "email": telecom(resource.get("telecom", []), "email"),
        "address": ", ".join(address.get("line", [])) or address.get("text"),
        "city": address.get("city"),
        "postcode": address.get("postalCode"),
        "contact_name": contact_name.get("text") or " ".join(
            [*contact_name.get("given", []), contact_name.get("family", "")]),
        "contact_relation": relation.get("text"),
        "contact_phone": telecom(contact.get("telecom", []), "phone"),
        # A Patient resource says nothing about allergies, so nor do we.
        "allergy_status": "not_recorded",
    }


def import_patient(resource: dict) -> int:
    """Save a patient found on the server. Return the MedDesk number."""
    require("use FHIR server")
    server, server_id = fhir_server(), resource.get("id")
    if not server_id:
        raise ValueError("This record has no id, so it cannot be imported.")
    known = patient_for_link(server, server_id)
    if known is not None:
        raise ValueError(f"Already in MedDesk as patient {known}.")
    return add_patient(patient_from_fhir(resource), fhir_link=(server, server_id))


def check_can_send(patient_id: int) -> dict:
    """Return the patient if sending is allowed, or raise ValueError."""
    require("use FHIR server", patient_id)
    patient = get_patient(patient_id)
    if patient is None:
        raise ValueError(f"Patient {patient_id} does not exist.")
    if not is_demo_patient(patient):
        raise ValueError("Only the invented demo patients can be sent, because "
                         "everyone can read a public test server.")
    server_id = link_for_patient(fhir_server(), patient_id)
    if server_id is not None:
        raise ValueError(f"Already on the server with id {server_id}.")
    return patient


def send_demo_patient(patient_id: int) -> str:
    """Send an invented patient to the server. Return the id it got there."""
    patient = check_can_send(patient_id)
    server = fhir_server()
    server_id = fhir_client.send_patient(patient)
    save_fhir_link(server, server_id, patient_id)
    return server_id
