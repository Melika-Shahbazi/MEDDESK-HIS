"""Turn patients and appointments into FHIR R4 resources (plain dictionaries).

Field names and codes were checked against https://hl7.org/fhir/R4/.
FHIR does not allow empty values, so a missing value is left out.
"""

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
