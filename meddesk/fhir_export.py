"""Turn patients and appointments into FHIR R4 resources and save them as JSON.

Run:  python -m meddesk.fhir_export

Field names and codes were checked against https://hl7.org/fhir/R4/.
FHIR does not allow empty values, so a missing value is left out.
"""
import json
from contextlib import closing
from pathlib import Path

from meddesk.access import COMMAND_LINE, record, start_session
from meddesk.appointments import list_appointments
from meddesk.config import data_folder
from meddesk.database import connect, create_tables
from meddesk.fhir_validation import fhir_errors
from meddesk.patients import list_patients

# Says which system gave the number. example.com shows that it is a demo.
PATIENT_NUMBER_SYSTEM = "https://example.com/meddesk/patient-number"

# FHIR R4 follows the iCal scale: 1 is the highest priority, 9 the lowest.
PRIORITY_NUMBERS = {"emergency": 1, "urgent": 3, "routine": 5}


def without_empty(values: dict) -> dict:
    """Return the dictionary without None, empty text, lists or dictionaries."""
    return {key: value for key, value in values.items() if value not in (None, "", [], {})}


def patient_resource(patient: dict) -> dict:
    """Build a FHIR Patient from a row of patients.get_patient()."""
    telecom = [{"system": system, "value": patient[system]}
               for system in ("phone", "email") if patient[system]]
    address = without_empty({
        "line": [patient["address"]] if patient["address"] else [],
        "city": patient["city"],
        "postalCode": patient["postcode"],
    })
    contact = without_empty({  # emergency contact
        "relationship": ([{"text": patient["contact_relation"]}]
                         if patient["contact_relation"] else []),
        "name": without_empty({"text": patient["contact_name"]}),
        "telecom": ([{"system": "phone", "value": patient["contact_phone"]}]
                    if patient["contact_phone"] else []),
    })
    return without_empty({
        "resourceType": "Patient",
        "id": str(patient["patient_id"]),
        "identifier": [{"system": PATIENT_NUMBER_SYSTEM, "value": str(patient["patient_id"])}],
        "name": [{"use": "official", "family": patient["last_name"],
                  "given": [patient["first_name"]]}],
        "gender": patient["gender"],
        "birthDate": patient["birth_date"],
        "telecom": telecom,
        "address": [address] if address else [],
        "contact": [contact] if contact else [],
        "generalPractitioner": ([{"display": patient["doctor_name"]}]
                                if patient["doctor_name"] else []),
    })


def allergy_resources(patient: dict) -> list[dict]:
    """Build the FHIR AllergyIntolerance resources of one patient.

    recorded      one resource per allergy
    none_known    one resource with the code "No known allergy"
    not_recorded  no resource: we say nothing, because we know nothing
    """
    if patient["allergy_status"] == "recorded":
        codes = [{"text": name} for name in patient["allergies"].splitlines()]
    elif patient["allergy_status"] == "none_known":
        # The FHIR R4 AllergyIntolerance page recommends this SNOMED CT code.
        codes = [{"coding": [{"system": "http://snomed.info/sct", "code": "716186003",
                              "display": "No known allergy"}],
                  "text": "No known allergy"}]
    else:
        codes = []

    return [{
        "resourceType": "AllergyIntolerance",
        "id": f"{patient['patient_id']}-{number}",
        # FHIR rule ait-1 requires a clinical status.
        "clinicalStatus": {"coding": [{
            "system": "http://terminology.hl7.org/CodeSystem/allergyintolerance-clinical",
            "code": "active"}]},
        "code": code,
        "patient": {"reference": f"Patient/{patient['patient_id']}"},
    } for number, code in enumerate(codes, start=1)]


def appointment_resource(appointment: dict) -> dict:
    """Build a FHIR Appointment from a row of appointments.list_appointments()."""
    # A pending appointment still waits for an answer from both people.
    answer = "needs-action" if appointment["status"] == "pending" else "accepted"
    return without_empty({
        "resourceType": "Appointment",
        "id": str(appointment["appointment_id"]),
        "status": appointment["status"],
        "appointmentType": {"text": appointment["appointment_type"]},
        "priority": PRIORITY_NUMBERS[appointment["priority"]],
        "description": appointment["reason"],
        "start": appointment["start_at"],
        "end": appointment["end_at"],
        "comment": appointment["notes"],
        "participant": [
            {"actor": {"reference": f"Patient/{appointment['patient_id']}",
                       "display": appointment["patient_name"]}, "status": answer},
            {"actor": {"display": appointment["doctor_name"]}, "status": answer},
        ],
    })


def export_all() -> list[Path]:
    """Write every record to data/fhir/ and return the file paths.

    Files of an earlier export are deleted first. Otherwise a removed allergy
    or patient would stay behind in an old file. If a resource is not valid
    FHIR R4, this raises ValueError and changes no file.
    """
    resources = []
    for patient in list_patients():
        resources.append(patient_resource(patient))
        resources.extend(allergy_resources(patient))
    resources.extend(appointment_resource(row) for row in list_appointments())

    errors = [error for resource in resources for error in fhir_errors(resource)]
    if errors:
        raise ValueError("Not exported, because of FHIR errors:\n" + "\n".join(errors))

    folder = data_folder() / "fhir"
    folder.mkdir(exist_ok=True)
    for resource_type in ("Patient", "AllergyIntolerance", "Appointment"):
        for old_file in folder.glob(f"{resource_type}-*.json"):
            old_file.unlink()

    paths = []
    for resource in resources:
        path = folder / f"{resource['resourceType']}-{resource['id']}.json"
        path.write_text(json.dumps(resource, indent=2, ensure_ascii=False), encoding="utf-8")
        paths.append(path)
    with closing(connect()) as connection, connection:
        record(connection, "Exported FHIR files")
    return paths


if __name__ == "__main__":
    create_tables()
    start_session(COMMAND_LINE)
    print(f"{len(export_all())} FHIR files saved in {data_folder() / 'fhir'}")
