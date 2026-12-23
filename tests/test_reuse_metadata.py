"""Check the metadata record against the official SHACL shapes.

This covers the mandatory properties, not whether each code exists in the
official code lists. So passing is not proof of HealthDCAT-AP compliance.
"""
from pathlib import Path

import pytest
from pyshacl import validate
from rdflib import RDF, Graph, URIRef
from rdflib.namespace import DCAT, DCTERMS, SH

from meddesk.reuse_export import COLUMNS, PRIVACY_NOTICE
from meddesk.reuse_metadata import DEMO, HEALTH, metadata_record

SHAPES = Path(__file__).parent / "shapes"


def load_shapes(file_name: str) -> Graph:
    """Read a shapes file and correct the rule that has no sh:path.

    The rule says: structured data needs a description of its variables. It is
    about the whole dataset, so it belongs on the shape, not under sh:property.
    """
    shapes = Graph().parse(SHAPES / file_name)
    for shape, rule in list(shapes.subject_objects(SH.property)):
        if (rule, SH.path, None) not in shapes:
            shapes.remove((shape, SH.property, rule))
            shapes.add((shape, SH["or"], shapes.value(rule, SH["or"])))
    return shapes


@pytest.fixture
def record():
    return Graph().parse(data=metadata_record(COLUMNS, 20, PRIVACY_NOTICE), format="turtle")


@pytest.mark.parametrize("file_name", [
    "dcat-ap-3.0.1-base.ttl", "healthdcat-ap-r9-non-public.ttl"])
def test_record_passes_the_official_shapes(record, file_name):
    passed, _, report = validate(record, shacl_graph=load_shapes(file_name))
    assert passed, report


@pytest.mark.parametrize("missing", [
    DCTERMS.accessRights, DCTERMS.provenance, DCAT.contactPoint,
    HEALTH.hdab, HEALTH.healthCategory, HEALTH.hasVariables])
def test_shapes_notice_a_missing_property(record, missing):
    # Without this test, shapes that check nothing would also "pass".
    record.remove((DEMO["reuse-dataset"], missing, None))
    passed, _, _ = validate(record, shacl_graph=load_shapes("healthdcat-ap-r9-non-public.ttl"))
    assert not passed


def test_record_states_its_limits(record):
    dataset = DEMO["reuse-dataset"]
    assert (dataset, RDF.type, DCAT.Dataset) in record
    text = str(record.value(dataset, DCTERMS.description))
    assert "still personal data under the GDPR" in text
    assert "Compliance is not claimed" in text
    assert all(not isinstance(o, URIRef) or "file://" not in o for o in record.objects())
