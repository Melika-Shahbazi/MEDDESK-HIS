"""Check resources against the official FHIR R4 (4.0.1) JSON schema.

The fhir.resources library accepts codes that do not exist, such as the
appointment status "completed", and it covers R4B instead of R4. The official
schema lists the allowed codes. It does not know the calendar (it accepts 30
February), number ranges (it accepts priority -1) or rules between fields, so
the tests use both.
"""
import json
import zipfile
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft6Validator

SCHEMA_FILE = Path(__file__).parent / "standards" / "fhir-r4.schema.json.zip"


@lru_cache  # read the large schema once, then keep it in memory
def r4_definitions() -> dict:
    """Return the schema's definitions: one per FHIR resource and data type."""
    with zipfile.ZipFile(SCHEMA_FILE) as archive:
        return json.loads(archive.read("fhir.schema.json"))["definitions"]


def fhir_errors(resource: dict) -> list[str]:
    """Return what is wrong with a resource. An empty list means no error found."""
    definitions = r4_definitions()
    resource_type = resource.get("resourceType")
    # Only resources have a resourceType field; data types do not.
    if "resourceType" not in definitions.get(resource_type, {}).get("properties", {}):
        return [f"Unknown resource type: {resource_type}"]
    # Point at the right definition, so messages are about this type only.
    schema = {"$ref": f"#/definitions/{resource_type}", "definitions": definitions}
    return [f"{resource_type}/{resource.get('id', '?')} {error.json_path}: {error.message}"
            for error in Draft6Validator(schema).iter_errors(resource)]
