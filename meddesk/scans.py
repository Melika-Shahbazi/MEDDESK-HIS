"""Read CT scans: DICOM files on disk, and which patient they are filed under.

A CT series is a folder with one DICOM file per slice. Attribute names follow
the DICOM standard, part 3 (CT Image). Only gray images are supported.
"""
from contextlib import closing
from datetime import date
from pathlib import Path

import numpy as np
import pydicom
from pydicom.errors import InvalidDicomError

from meddesk.access import record, require
from meddesk.clock import display_date
from meddesk.config import data_folder
from meddesk.database import connect

# name -> (center, width) in Hounsfield units: water is 0, air is -1000.
# Common teaching values. Hospitals choose their own.
WINDOWS = {
    "Brain": (40, 80),
    "Soft tissue": (40, 400),
    "Lung": (-600, 1500),
    "Bone": (400, 1800),
}

# What pydicom raises for a file that is damaged, incomplete or not supported
READ_ERRORS = (InvalidDicomError, OSError, AttributeError, KeyError, ValueError, TypeError,
               NotImplementedError, RuntimeError)


def scans_folder() -> Path:
    folder = data_folder() / "scans"
    folder.mkdir(exist_ok=True)
    return folder


def list_scans(patient_id: int) -> list[dict]:
    """Return the scans filed under a patient, newest first."""
    require("read scans", patient_id)
    with closing(connect()) as connection:
        return [dict(row) for row in connection.execute(
            "SELECT * FROM scan WHERE patient_id = ? ORDER BY taken_on DESC, scan_id DESC",
            (patient_id,))]


def read_series(folder: Path) -> list[pydicom.Dataset]:
    """Read all slices of one series, in order from one end to the other."""
    files = sorted(folder.glob("*.dcm"))
    if not files:
        raise ValueError("The files of this scan are missing.")
    try:
        slices = [pydicom.dcmread(file) for file in files]
        # A folder with two series would mix images of two examinations.
        if len({item.SeriesInstanceUID for item in slices}) != 1:
            raise ValueError("This folder holds more than one series.")
        if len({(item.Rows, item.Columns, *item.ImageOrientationPatient)
                for item in slices}) != 1:
            raise ValueError("The slices do not have the same size and direction.")
        if any(item.PhotometricInterpretation not in ("MONOCHROME1", "MONOCHROME2")
               for item in slices):
            raise ValueError("MedDesk shows gray images only.")
        # File names and numbers can be wrong. The position in the body is not.
        return sorted(slices, key=slice_position)
    except READ_ERRORS as error:
        raise ValueError(f"This scan cannot be read: {error}") from error


def slice_position(item: pydicom.Dataset) -> float:
    """Return where a slice lies, in mm, along the direction across the slices."""
    row, column = np.reshape(np.array(item.ImageOrientationPatient, dtype=float), (2, 3))
    return float(np.dot(np.cross(row, column), np.array(item.ImagePositionPatient, dtype=float)))


def hounsfield(item: pydicom.Dataset) -> np.ndarray:
    """Turn the stored numbers of a slice into Hounsfield units.

    A window has a meaning only after this step: files store shifted numbers.
    """
    return item.pixel_array * float(item.RescaleSlope) + float(item.RescaleIntercept)


def apply_window(values: np.ndarray, center: float, width: float) -> np.ndarray:
    """Turn Hounsfield units into gray, from 0 (black) to 255 (white).

    The LINEAR formula of DICOM part 3, C.11.2.1.2.1. The window is the range
    that gets shades of gray. Everything below is black, everything above white.
    """
    if width <= 1:
        raise ValueError("The width of a window must be larger than 1.")
    gray = ((values - (center - 0.5)) / (width - 1) + 0.5) * 255
    return np.clip(np.rint(gray), 0, 255).astype(np.uint8)


def edge_letters(orientation: list[float]) -> dict[str, str]:
    """Return which side of the patient is at each edge of the picture.

    Usually the patient's right is on the left of the picture, as if you look
    from the feet. The letters prevent mixing up the sides.
    """
    names = [("L", "R"), ("P", "A"), ("H", "F")]  # DICOM axes: x, y, z

    def letters(direction) -> tuple[str, str]:
        axis = int(np.argmax(np.abs(direction)))
        ahead, behind = names[axis]
        return (ahead, behind) if direction[axis] > 0 else (behind, ahead)

    row, column = np.reshape(np.array(orientation, dtype=float), (2, 3))
    (right, left), (bottom, top) = letters(row), letters(column)
    return {"left": left, "right": right, "top": top, "bottom": bottom}


def identity_problems(slices: list[pydicom.Dataset], patient: dict) -> list[str]:
    """Compare the person in the files with the open patient, in every slice."""
    problems = []
    expected = str(patient["patient_id"])
    found = {str(item.get("PatientID") or "").strip() for item in slices}
    if found != {expected}:
        shown = ", ".join(sorted(number or "no ID" for number in found))
        problems.append(f"The files say patient ID {shown}, but the open patient has ID {expected}.")
    births = {str(item.get("PatientBirthDate") or "").strip() for item in slices} - {""}
    if births - {patient["birth_date"].replace("-", "")}:
        problems.append("The birth date in the files is different.")
    return problems


def gap_warning(positions: list[float]) -> str:
    """Return a warning if the distance between slices is not regular."""
    distances = np.diff(positions)
    if len(distances) and not np.allclose(distances, np.median(distances), atol=0.1):
        return "The distance between the slices is not regular. A slice may be missing."
    return ""


def scan_facts(slices: list[pydicom.Dataset]) -> list[tuple[str, str]]:
    """Return what the files say about themselves, for the screen."""
    first = slices[0]
    taken = str(first.get("StudyDate") or "")
    try:
        taken = display_date(date.fromisoformat(taken))
    except ValueError:
        taken = taken or "Not recorded"
    height, width = first.PixelSpacing
    return [
        ("Name in the files", str(first.get("PatientName") or "Not recorded").replace("^", ", ")),
        ("Patient ID in the files", str(first.get("PatientID") or "Not recorded")),
        ("Taken on", taken),
        ("Kind", str(first.get("Modality") or "Not recorded")),
        ("Series", str(first.get("SeriesDescription") or "Not recorded")),
        ("Image", f"{first.Columns} x {first.Rows} pixels, "
                  f"{float(width):.2f} x {float(height):.2f} mm each"),
        ("Slice thickness", f"{first.SliceThickness} mm" if first.get("SliceThickness")
         else "Not recorded"),
    ]


def load_scan(scan_id: int, patient: dict) -> dict:
    """Read a scan for the patient who is open, and write it in the audit log.

    The result holds the images in Hounsfield units and the problems the
    screen must show. Raises ValueError with a message for the user.
    """
    require("read scans", patient["patient_id"])
    with closing(connect()) as connection:
        row = connection.execute("SELECT * FROM scan WHERE scan_id = ? AND patient_id = ?",
                                 (scan_id, patient["patient_id"])).fetchone()
    if row is None:
        raise ValueError("This scan is not filed under this patient.")

    slices = read_series(scans_folder() / row["folder"])
    first = slices[0]
    try:
        images = np.stack([hounsfield(item) for item in slices])
        positions = [slice_position(item) for item in slices]
        scan = {
            **dict(row),
            "images": images,
            "positions": positions,
            "inverted": first.PhotometricInterpretation == "MONOCHROME1",
            # Real height divided by real width: pixels are not always square.
            "shape": (first.Rows * float(first.PixelSpacing[0]))
                     / (first.Columns * float(first.PixelSpacing[1])),
            "letters": edge_letters(first.ImageOrientationPatient),
            "facts": scan_facts(slices),
            "identity_problems": identity_problems(slices, patient),
            "gap_warning": gap_warning(positions),
        }
    except READ_ERRORS as error:
        raise ValueError(f"This scan cannot be shown: {error}") from error

    detail = f"scan {scan_id}"
    if scan["identity_problems"]:
        detail += ", identity does not match"
    with closing(connect()) as connection, connection:
        record(connection, "Opened scan", patient["patient_id"], detail)
    return scan


def slice_picture(scan: dict, number: int, center: float, width: float) -> np.ndarray:
    """Return one slice as gray values, ready for the screen."""
    gray = apply_window(scan["images"][number], center, width)
    return 255 - gray if scan["inverted"] else gray
