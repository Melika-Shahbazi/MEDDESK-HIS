"""DICOM: right values, right order, right side, right patient."""
from contextlib import closing

import numpy as np
import pydicom
import pytest
from pydicom.pixels import apply_modality_lut, apply_windowing

from meddesk.access import COMMAND_LINE, audit_entries, start_session
from meddesk.database import connect
from meddesk.demo_scans import create_demo_scans
from meddesk.patients import get_patient
from meddesk.scans import (WINDOWS, apply_window, edge_letters, gap_warning, hounsfield,
                           list_scans, load_scan, scans_folder, slice_picture)
from meddesk.users import log_in


def load(patient_id, position=0):
    return load_scan(list_scans(patient_id)[position]["scan_id"], get_patient(patient_id))


def edit_files(name, change):
    """Change every slice file of a scan. change(dataset, number)"""
    for number, path in enumerate(sorted((scans_folder() / name).glob("*.dcm"))):
        item = pydicom.dcmread(path)
        change(item, number)
        item.save_as(path)


def test_demo_scans_are_marked_as_invented_and_added_once(scans):
    assert create_demo_scans() == 0
    item = pydicom.dcmread(scans_folder() / "demo-head" / "slice-001.dcm")
    assert "Not a real person" in item.ImageComments
    assert item.PatientName == "Demostone^Celia"
    assert item.file_meta.MediaStorageSOPInstanceUID == item.SOPInstanceUID


def test_values_are_hounsfield_units(scans):
    images = load(4)["images"]
    assert images.shape == (40, 256, 256)
    middle = images[20]
    assert middle[0, 0] == pytest.approx(-1000, abs=30)     # air
    assert middle[180:190, 128].mean() == pytest.approx(36, abs=5)  # brain


def test_window_follows_the_dicom_formula():
    values = np.array([-1000, 0, 40, 80, 3000])
    assert apply_window(values, 40, 80).tolist() == [0, 0, 129, 255, 255]
    with pytest.raises(ValueError):
        apply_window(values, 40, 1)


@pytest.mark.parametrize("center, width", WINDOWS.values())
def test_window_agrees_with_pydicom(scans, center, width):
    item = pydicom.dcmread(scans_folder() / "demo-chest" / "slice-020.dcm")
    item.WindowCenter, item.WindowWidth = center, width
    theirs = apply_windowing(apply_modality_lut(item.pixel_array, item), item)
    # pydicom spreads the gray over what 12 bits can hold: -1024 to 3071 HU.
    theirs = (theirs + 1024) / 4095 * 255
    assert np.abs(theirs - apply_window(hounsfield(item), center, width)).max() <= 1


def test_slices_are_sorted_by_position_not_by_name(scans):
    before = load(4)
    folder = scans_folder() / "demo-head"
    (folder / "slice-001.dcm").rename(folder / "zzz.dcm")
    edit_files("demo-head", lambda item, number: setattr(item, "InstanceNumber", 1))
    after = load(4)
    assert after["positions"] == sorted(before["positions"]) == before["positions"]
    assert np.array_equal(before["images"], after["images"])


def test_sides_of_the_patient(scans):
    scan = load(4)
    assert scan["letters"] == {"left": "R", "right": "L", "top": "A", "bottom": "P"}
    # The dense spot is on the patient's left: the right half of the picture.
    spot = scan["images"][22, 145:158, 162:175].mean()
    mirror = scan["images"][22, 145:158, 81:94].mean()
    assert spot > 60 and mirror < 40
    assert edge_letters([-1, 0, 0, 0, 1, 0])["left"] == "L"
    assert edge_letters([1, 0, 0, 0, 0, -1])["top"] == "H"


def test_scan_of_the_right_patient_has_no_warning(scans):
    for number in (4, 2):
        scan = load(number, -1)
        assert scan["identity_problems"] == [] and scan["gap_warning"] == ""


def test_scan_of_another_patient_is_noticed_and_recorded(scans):
    problems = load(2)["identity_problems"]
    assert problems == ["The files say patient ID 1, but the open patient has ID 2."]
    assert audit_entries()[0]["action"] == "Opened scan"
    assert "does not match" in audit_entries()[0]["detail"]


@pytest.mark.parametrize("change, message", [
    (lambda item, n: setattr(item, "PatientID", ""), "no ID"),
    (lambda item, n: n == 7 and setattr(item, "PatientID", "9"), "ID 4, 9"),  # one slice only
    (lambda item, n: setattr(item, "PatientBirthDate", "19900405"), "birth date"),
])
def test_every_slice_is_checked(scans, change, message):
    edit_files("demo-head", change)
    assert any(message in problem for problem in load(4)["identity_problems"])


def test_missing_slice_is_noticed(scans):
    (scans_folder() / "demo-head" / "slice-010.dcm").unlink()
    assert "may be missing" in load(4)["gap_warning"]
    assert gap_warning([0.0]) == ""


def test_inverted_files_look_the_same(scans):
    scan = load(4)
    normal = slice_picture(scan, 20, 40, 80)
    scan["inverted"] = True
    assert np.array_equal(slice_picture(scan, 20, 40, 80), 255 - normal)


@pytest.mark.parametrize("change", [
    lambda folder: [path.unlink() for path in folder.glob("*.dcm")],
    lambda folder: (folder / "slice-003.dcm").write_bytes(b"not DICOM"),
    lambda folder: edit_files(folder.name, lambda item, n: delattr(item, "PixelData")),
    lambda folder: edit_files(folder.name, lambda item, n: delattr(item, "RescaleSlope")),
    lambda folder: edit_files(folder.name, lambda item, n: n == 3 and setattr(
        item, "SeriesInstanceUID", "1.2.3")),
    lambda folder: edit_files(folder.name, lambda item, n: setattr(
        item, "PhotometricInterpretation", "RGB")),
])
def test_damaged_scans_are_explained(scans, change):
    change(scans_folder() / "demo-head")
    with pytest.raises(ValueError, match="scan"):
        load(4)


def test_only_own_doctors_open_scans(scans):
    with closing(connect()) as connection, connection:
        connection.execute("UPDATE scan SET patient_id = 3 WHERE folder = 'demo-head'")
        other = connection.execute(
            "SELECT scan_id FROM scan WHERE folder = 'demo-head'").fetchone()[0]
    own = get_patient(2)
    for username in ("ada", "reception", "alma", "admin"):
        log_in(username, scans[username])
        with pytest.raises(ValueError):
            load_scan(other, {"patient_id": 3, "birth_date": "1958-11-23"})
        with pytest.raises(ValueError):
            load_scan(other, own)  # an own patient, but someone else's scan
    start_session(COMMAND_LINE)
    assert not [e for e in audit_entries() if e["action"] == "Opened scan"]
