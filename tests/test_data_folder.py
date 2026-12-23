"""Bug 3: the database and the JSON files share one data folder."""
import json
from contextlib import closing

import pytest

from meddesk import fhir_export
from meddesk.config import data_folder, database_path
from meddesk.database import connect
from meddesk.demo_data import load_demo_data
from meddesk.fhir_export import export_all


def test_files_go_to_the_data_folder_from_any_current_folder(tmp_path_factory, monkeypatch):
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    monkeypatch.chdir(elsewhere)
    load_demo_data()
    paths = export_all()
    assert database_path().parent == data_folder()
    assert {path.parent for path in paths} == {data_folder() / "fhir"}
    assert list(elsewhere.iterdir()) == []  # nothing in the current folder


def test_export_replaces_old_files_and_keeps_other_files():
    load_demo_data()
    export_all()
    note = data_folder() / "fhir" / "my-note.json"
    note.write_text("{}")
    with closing(connect()) as connection, connection:
        connection.execute("UPDATE patient SET allergy_status = 'not_recorded',"
                           " allergies = NULL WHERE patient_id = 1")
    paths = export_all()
    assert not (data_folder() / "fhir" / "AllergyIntolerance-1-1.json").exists()
    assert note.exists()
    assert json.loads(paths[0].read_text(encoding="utf-8"))["id"] == "1"


def test_invalid_resource_stops_the_export_and_keeps_old_files(monkeypatch):
    load_demo_data()
    old_files = export_all()
    monkeypatch.setitem(fhir_export.PRIORITY_NUMBERS, "routine", "low")  # must be a number
    with pytest.raises(ValueError, match="FHIR errors"):
        export_all()
    assert all(path.exists() for path in old_files)
