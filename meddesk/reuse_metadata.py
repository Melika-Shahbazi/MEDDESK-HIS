"""Write the catalog record of the reuse dataset, as RDF in Turtle format.

The record follows HealthDCAT-AP Release 9 (European Commission draft, May 2026)
for non-public health data:
https://data.health.europa.eu/healthdcat-ap/releases/release-9/
Organizations, contacts and web addresses are invented (example.com).
"""
from rdflib import RDF, RDFS, BNode, Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCAT, DCTERMS, FOAF, XSD

from meddesk.clock import clinic_today

# Vocabularies that rdflib does not include. Addresses copied from Release 9.
CSVW = Namespace("http://www.w3.org/ns/csvw#")
CV = Namespace("http://data.europa.eu/m8g/")
DCATAP = Namespace("http://data.europa.eu/r5r/")
DPV = Namespace("https://w3id.org/dpv#")
DPV_PD = Namespace("https://w3id.org/dpv/dpv-pd#")
HEALTH = Namespace("https://data.health.europa.eu/healthdcat-ap/ns/health/")
VCARD = Namespace("http://www.w3.org/2006/vcard/ns#")
EU_CODES = "http://publications.europa.eu/resource/authority/"

DEMO = Namespace("https://example.com/meddesk/")
EHDS_REGULATION = URIRef("http://data.europa.eu/eli/reg/2025/327/oj")


def english(text: str) -> Literal:
    return Literal(text, lang="en")


def add_organization(graph: Graph, name: str, email: str) -> BNode:
    """Add an invented organization with a contact point."""
    organization, contact = BNode(), BNode()
    graph.add((organization, RDF.type, FOAF.Agent))
    graph.add((organization, FOAF.name, english(name)))
    graph.add((organization, CV.contactPoint, contact))
    graph.add((contact, RDF.type, CV.ContactPoint))
    graph.add((contact, CV.email, Literal(email)))
    return organization


def add_variables(graph: Graph, dataset: URIRef, columns: dict) -> None:
    """Describe every column, from the same list as data_dictionary.csv."""
    group = BNode()
    graph.add((dataset, HEALTH.hasVariables, group))
    graph.add((group, RDF.type, CSVW.TableGroup))
    graph.add((group, DCTERMS.title, english("Variables of the MedDesk demo dataset")))
    for file_name, file_columns in columns.items():
        table = BNode()
        graph.add((group, CSVW.table, table))
        graph.add((table, RDF.type, CSVW.Table))
        graph.add((table, DCTERMS.title, english(file_name)))
        for name, data_type, description, _allowed in file_columns:
            column = BNode()
            graph.add((table, CSVW.column, column))
            graph.add((column, RDF.type, CSVW.Column))
            graph.add((column, CSVW.name, Literal(name)))
            graph.add((column, CSVW.title, english(name.replace("_", " "))))
            graph.add((column, DCTERMS.description, english(description)))
            graph.add((column, CSVW.datatype, Literal(data_type)))


def metadata_record(columns: dict, patient_count: int, privacy_notice: str) -> str:
    """Return the record as text. columns is reuse_export.COLUMNS."""
    graph = Graph()
    for prefix, namespace in {"csvw": CSVW, "cv": CV, "dcatap": DCATAP, "dpv": DPV,
                              "dpv-pd": DPV_PD, "healthdcatap": HEALTH,
                              "vcard": VCARD}.items():
        graph.bind(prefix, namespace)

    dataset, contact, provenance = DEMO["reuse-dataset"], BNode(), BNode()
    description = (
        "Appointments and patients of an invented clinic, from a portfolio demo. "
        "The people do not exist. The record treats them as real patients would be "
        f"treated. {privacy_notice} This record follows the structure of "
        "HealthDCAT-AP Release 9. Compliance is not claimed.")

    # Each line is one statement about the dataset: (property, value).
    for prop, value in [
        (RDF.type, DCAT.Dataset),
        (DCTERMS.title, english("MedDesk demo: pseudonymized appointments")),
        (DCTERMS.description, english(description)),
        (DCTERMS.identifier, Literal("meddesk-demo-reuse")),
        (DCTERMS.issued, Literal(clinic_today())),
        (DCTERMS.language, URIRef(EU_CODES + "language/ENG")),
        (DCTERMS.accessRights, URIRef(EU_CODES + "access-right/NON_PUBLIC")),
        (DCTERMS.type, URIRef(EU_CODES + "dataset-type/TEST_DATA")),
        (DCATAP.applicableLegislation, EHDS_REGULATION),
        (DCAT.theme, URIRef(EU_CODES + "data-theme/HEAL")),
        (DCAT.keyword, english("appointments")),
        (DCAT.keyword, english("demo data")),
        # "Electronic health records", the code used in the official example.
        (HEALTH.healthCategory, URIRef(
            "https://hdeu-dcat.data.health.europa.eu/resource/authority/healthcategories/EHRS")),
        (HEALTH.hasStructuredData, Literal(True)),
        (HEALTH.numberOfUniqueIndividuals,
         Literal(patient_count, datatype=XSD.nonNegativeInteger)),
        (DPV.hasPersonalData, DPV_PD.Age),
        (DPV.hasPersonalData, DPV_PD.Gender),
        (DCTERMS.publisher, add_organization(
            graph, "MedDesk demo clinic (invented)", "clinic@example.com")),
        # The Health Data Access Body decides who may use the data.
        (HEALTH.hdab, add_organization(
            graph, "Health data access body (invented)", "access@example.com")),
        (DCAT.contactPoint, contact),
        (DCTERMS.provenance, provenance),
        (DCAT.distribution, DEMO["reuse-dataset-csv"]),
    ]:
        graph.add((dataset, prop, value))

    graph.add((contact, RDF.type, VCARD.Kind))
    graph.add((contact, VCARD.hasEmail, URIRef("mailto:data@example.com")))

    graph.add((provenance, RDF.type, DCTERMS.ProvenanceStatement))
    graph.add((provenance, RDFS.label, english(
        "Generated by the MedDesk demo data script, then pseudonymized by MedDesk: "
        "random keys, birth year only, appointment month only, no free text.")))

    files = DEMO["reuse-dataset-csv"]
    graph.add((files, RDF.type, DCAT.Distribution))
    graph.add((files, DCTERMS.title, english("CSV files")))
    graph.add((files, DCAT.accessURL, DEMO["request-access"]))
    graph.add((files, DCTERMS["format"], URIRef(EU_CODES + "file-type/CSV")))
    graph.add((files, DCATAP.applicableLegislation, EHDS_REGULATION))

    add_variables(graph, dataset, columns)
    return graph.serialize(format="turtle")
