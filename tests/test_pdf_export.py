"""The PDF must identify the patient on every page and be honest on allergies."""
from contextlib import closing
from datetime import date

import pytest
from PySide6.QtPdf import QPdfDocument

from meddesk.config import data_folder
from meddesk.database import connect
from meddesk.demo_data import load_demo_data
from meddesk.patients import add_patient
from meddesk.pdf_export import NOT_CLINICAL, export_patient_pdf


def read_pages(path) -> list[str]:
    """Return the text of each page."""
    document = QPdfDocument()
    assert document.load(str(path)) == QPdfDocument.Error.None_
    pages = [" ".join(document.getAllText(page).text().split())
             for page in range(document.pageCount())]
    document.close()
    return pages


@pytest.mark.parametrize("patient_id, allergies", [
    (1, "Allergies: Penicillin"), (2, "Allergies not recorded"), (4, "No known allergies")])
def test_summary_content(patient_id, allergies):
    load_demo_data()
    path = export_patient_pdf(patient_id)
    assert path == data_folder() / "pdf" / f"patient-{patient_id}.pdf"
    text = read_pages(path)[0]
    assert allergies in text
    assert f"patient ID {patient_id}" in text
    assert NOT_CLINICAL in text


def test_long_record_names_the_patient_on_every_page():
    load_demo_data()
    with closing(connect()) as connection, connection:
        connection.execute("UPDATE appointment SET patient_id = 1")
    pages = read_pages(export_patient_pdf(1))
    assert len(pages) > 1
    for page in pages:
        assert "Alma Demobirch, born 05 Apr 1990, patient ID 1" in page
        assert "Allergies: Penicillin" in page
        assert NOT_CLINICAL in page


def test_special_characters_are_kept(database):
    number = add_patient({"first_name": "Zoë <b>", "last_name": "Demo & Çelik",
                          "birth_date": date(1990, 4, 5), "gender": "female"})
    text = read_pages(export_patient_pdf(number))[0]
    assert "Zoë <b> Demo & Çelik" in text
    assert "No appointments" in text


def test_missing_patient_is_explained(database):
    with pytest.raises(ValueError, match="does not exist"):
        export_patient_pdf(999)
