"""Create invented CT scans for the demo patients.

Run:  python -m meddesk.demo_scans

The images are calculated from simple shapes (a "phantom"). No real person and
no real scan is behind them. One scan is filed under the wrong patient on
purpose, to show the warning.
"""
from contextlib import closing
from datetime import date

import numpy as np
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, generate_uid

from meddesk.database import connect, create_tables
from meddesk.scans import scans_folder

SIZE = 256             # pixels
SLICES = 40
SLICE_DISTANCE = 4.0   # mm
STORED_ZERO = 1024     # CT files store HU + 1024, so numbers are not negative

# (folder, body part, person in the files, patient it is filed under, date)
DEMO_SCANS = [
    ("demo-head", "head", ("Celia", "Demostone"), ("Celia", "Demostone"), date(2026, 12, 14)),
    ("demo-chest", "chest", ("Alma", "Demobirk"), ("Alma", "Demobirk"), date(2026, 12, 16)),
    # Two patients with almost the same name and the same birth date.
    ("demo-wrong-patient", "head", ("Alma", "Demobirch"), ("Alma", "Demobirk"), date(2026, 12, 17)),
]

# Shapes of each phantom: (center x, y, z), (half size x, y, z) in mm, and
# Hounsfield units. A later shape covers an earlier one. In DICOM, x grows to
# the patient's left, y to the back, z to the head.
PHANTOMS = {
    "head": {"field": 240, "shapes": [
        ((0, 0, 0), (78, 98, 95), 30),          # skin
        ((0, 0, 0), (74, 94, 91), 1000),        # skull
        ((0, 0, 0), (67, 87, 84), 36),          # brain
        ((-11, -8, 8), (7, 30, 22), 6),         # fluid spaces
        ((11, -8, 8), (7, 30, 22), 6),
        ((38, 22, 12), (13, 15, 14), 66),       # a dense spot, on the left side
    ]},
    "chest": {"field": 380, "shapes": [
        ((0, 0, 0), (170, 115, 400), -90),      # fat
        ((0, 0, 0), (158, 103, 400), 50),       # muscle
        ((0, 0, 0), (140, 90, 130), 500),       # ribs, simplified as a shell
        ((0, 0, 0), (133, 83, 122), 40),
        ((-70, -2, 0), (54, 70, 105), -860),    # lungs
        ((70, -2, 0), (54, 70, 105), -860),
        ((18, -22, -15), (48, 42, 50), 45),     # heart, more to the left
        ((0, 74, 0), (18, 19, 400), 650),       # spine
        ((-82, 18, 20), (8, 8, 8), 35),         # a small nodule, on the right side
    ]},
}


def phantom_slice(body_part: str, z: float, noise: np.random.Generator) -> np.ndarray:
    """Calculate one slice in Hounsfield units."""
    phantom = PHANTOMS[body_part]
    axis = (np.arange(SIZE) - (SIZE - 1) / 2) * phantom["field"] / SIZE
    x, y = np.meshgrid(axis, axis)
    image = np.full((SIZE, SIZE), -1000.0)  # air
    for (cx, cy, cz), (rx, ry, rz), value in phantom["shapes"]:
        inside = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 + ((z - cz) / rz) ** 2 <= 1
        image[inside] = value
    return image + noise.normal(0, 4, image.shape)


def slice_file(patient: dict, name: str, body_part: str, taken_on: date, number: int,
               noise: np.random.Generator) -> Dataset:
    """Build the DICOM file of one slice."""
    z = (number - (SLICES - 1) / 2) * SLICE_DISTANCE
    spacing = PHANTOMS[body_part]["field"] / SIZE
    corner = -(SIZE - 1) / 2 * spacing  # center of the first pixel

    item = Dataset()
    item.file_meta = FileMetaDataset()
    item.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    item.SOPClassUID = CTImageStorage
    # The same input gives the same UID, so a second run gives the same files.
    item.SOPInstanceUID = generate_uid(entropy_srcs=["meddesk", name, str(number)])
    item.SeriesInstanceUID = generate_uid(entropy_srcs=["meddesk", name, "series"])
    item.StudyInstanceUID = generate_uid(entropy_srcs=["meddesk", name, "study"])
    item.FrameOfReferenceUID = generate_uid(entropy_srcs=["meddesk", name, "frame"])
    item.PatientName = f"{patient['last_name']}^{patient['first_name']}"
    item.PatientID = str(patient["patient_id"])
    item.PatientBirthDate = patient["birth_date"].replace("-", "")
    item.PatientSex = {"male": "M", "female": "F", "other": "O"}.get(patient["gender"], "")
    item.StudyDate = item.SeriesDate = item.ContentDate = taken_on.strftime("%Y%m%d")
    item.StudyTime = item.ContentTime = "100000"
    item.StudyID = "1"
    item.AccessionNumber = item.ReferringPhysicianName = item.PositionReferenceIndicator = ""
    item.Modality = "CT"
    item.Manufacturer = "MedDesk phantom generator"
    item.SeriesDescription = f"Phantom {body_part}, not a real scan"
    item.ImageComments = "Calculated image. Not a real person."
    item.ImageType = ["DERIVED", "SECONDARY", "AXIAL"]
    item.SeriesNumber = item.AcquisitionNumber = 1
    item.InstanceNumber = number + 1
    item.KVP = None  # no X-ray tube was involved
    item.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
    item.ImagePositionPatient = [round(corner, 4), round(corner, 4), z]
    item.PixelSpacing = [spacing, spacing]
    item.SliceThickness = SLICE_DISTANCE
    item.RescaleSlope, item.RescaleIntercept, item.RescaleType = 1, -STORED_ZERO, "HU"
    stored = np.clip(np.rint(phantom_slice(body_part, z, noise)) + STORED_ZERO, 0, 4095)
    item.set_pixel_data(stored.astype(np.uint16), "MONOCHROME2", 12, generate_instance_uid=False)
    return item


def create_demo_scans() -> int:
    """Write the missing scans and file them. Return how many were added."""
    added = 0
    noise = np.random.default_rng(400)  # fixed, so every run gives the same images
    with closing(connect()) as connection:
        def find(person: tuple[str, str]) -> dict:
            row = connection.execute(
                "SELECT * FROM patient WHERE first_name = ? AND last_name = ?", person).fetchone()
            if row is None:
                raise ValueError("Add the demo people first: python -m meddesk.demo_data")
            return dict(row)

        for name, body_part, in_files, filed_under, taken_on in DEMO_SCANS:
            if connection.execute("SELECT 1 FROM scan WHERE folder = ?", (name,)).fetchone():
                continue
            person, owner = find(in_files), find(filed_under)
            folder = scans_folder() / name
            folder.mkdir(exist_ok=True)
            for number in range(SLICES):
                slice_file(person, name, body_part, taken_on, number, noise).save_as(
                    folder / f"slice-{number + 1:03}.dcm", enforce_file_format=True)
            with connection:
                connection.execute(
                    "INSERT INTO scan (patient_id, folder, description, modality, taken_on)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (owner["patient_id"], name, f"CT {body_part} (phantom)", "CT",
                     taken_on.isoformat()))
            added += 1
    return added


def main() -> None:
    create_tables()
    try:
        added = create_demo_scans()
    except ValueError as error:
        raise SystemExit(str(error))
    print(f"{added} invented scans added in {scans_folder()}" if added
          else "The demo scans already exist.")


if __name__ == "__main__":
    main()
