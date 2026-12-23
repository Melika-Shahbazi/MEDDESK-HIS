# MedDesk HIS

A small hospital information system for the desktop, built to practice health
data standards: FHIR R4, data reuse and safe patient identification.

> **Not for clinical use.** This is a portfolio demo. Every patient, doctor and
> clinic in it is invented.

![Patient list, with a hospital wristband that shows name, birth date, ID and allergies](docs/images/patients.png)

## What it does

- **Patient list** with search, details and appointments. A "wristband" at the
  top always shows who is open: name, birth date, age, ID and allergies.
- **Registration and booking**, with each error next to its field. A doctor cannot
  be booked twice at the same time. Cancelled appointments stay in the record.
- **PDF summary** with the patient and the allergies on every page.
- **FHIR R4 client**: search patients on a FHIR server, import one, or send an
  invented one. Problems are explained in plain English.
- **FHIR export** of patients, allergies and appointments, checked against the
  official R4 schema before anything is written.
- **Data reuse export**: a pseudonymized dataset with a data dictionary, a
  privacy risk check and a metadata record.

![Booking window: the doctor is already busy at that time](docs/images/booking.png)

![Search on a public FHIR test server](docs/images/fhir-search.png)

## Try it

You need Python 3.13. Tested on macOS.

```bash
git clone https://github.com/Melika-Shahbazi/MEDDESK-HIS.git
cd MEDDESK-HIS
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python -m meddesk.demo_data   # add 20 invented patients
python -m meddesk             # open the application
```

Other commands:

```bash
python -m pytest                 # run the tests (no internet needed)
python -m meddesk.fhir_export    # write FHIR files to data/fhir/
python -m meddesk.reuse_export   # write the pseudonymized dataset to data/reuse/
```

| Setting (environment variable) | Meaning | Default |
|---|---|---|
| `MEDDESK_DATA` | Folder for the database and exports | `data/` |
| `MEDDESK_FHIR_SERVER` | Address of the FHIR R4 server | `https://hapi.fhir.org/baseR4` |

The default FHIR server is a public test server: everyone can read what is sent
there, and its records come from strangers. Search only for invented names.

## How it is built

```mermaid
flowchart TD
    UI["Window (PySide6)<br>meddesk/ui"] --> P["Patients and appointments<br>patients.py, appointments.py"]
    UI --> T["Import and send rules<br>fhir_transfer.py"]
    T --> P
    T --> C["HTTP client<br>fhir_client.py"]
    C <--> S[("FHIR R4 server")]
    P --> DB[("SQLite database<br>schema.sql")]
    P --> PDF["PDF summary<br>pdf_export.py"]
    P --> F["FHIR export<br>fhir_export.py"]
    F --> V["Official R4 schema check<br>fhir_validation.py"]
    C --> V
    DB --> R["Data reuse export<br>reuse_export.py"]
```

See [docs/database.md](docs/database.md) for the tables and the reasons behind them.

## Design choices

- **Three allergy states.** Not recorded, none known, or a list. An empty field
  never looks like "no allergies", on screen or in FHIR.
- **The right patient.** Patient numbers are neutral counters. Sending and
  importing ask for confirmation by name. Only a highlighted row can be imported.
- **Rules in the database.** Foreign keys and checks refuse wrong data, whichever
  screen sends it. Appointment times include their UTC offset.
- **Public server, invented data only.** The application sends only patients from
  its own demo list, and marks them with the FHIR label for test data.
- **Pseudonymized is not anonymous.** The reuse export has random keys, birth
  year and appointment month only. It is still personal data under the GDPR, and
  its report says how many patients are unique.

## Limits

- No login, roles or automatic lock yet: everyone who opens the app sees everything.
- A saved patient cannot be edited yet.
- The metadata record has all the mandatory fields of HealthDCAT-AP Release 9 (a
  draft), checked with the official rules after correcting one broken rule in
  them. I did not check that every code in it, such as the health category,
  exists in the official EU lists. **Compliance is not claimed.**
- The schema check covers structure and codes, not every FHIR rule.
- The privacy risk check looks at two columns only.
- Not tested with a screen reader, or on Windows and Linux.

**Next:** login by role, a DICOM viewer linked
to the patient, and HL7 v2 messages.

## Credits

MedDesk started as a group project for the course INFO-H400 at the Université
libre de Bruxelles (ULB), by **Melika Shahbazi**, **Cauviya Sri Kirubanandan**,
**Daniel Alejandro** and **Emmanuel Sindayigaya**.

- **The team's version**, made with tkinter, is the
  [first commit](https://github.com/Melika-Shahbazi/MEDDESK-HIS/tree/9a4329b),
  unchanged ([original repository](https://github.com/Alejandro-Dl/FHIR-App)).
- **Everything after it** (`meddesk/`, `tests/`, `docs/`) is Melika Shahbazi's
  extension.

Included files from others:
[Atkinson Hyperlegible](meddesk/ui/fonts/OFL.txt) font by the Braille Institute
(SIL Open Font License), the [FHIR R4 schema](meddesk/standards/README.md) by HL7
(CC0), and the [HealthDCAT-AP and DCAT-AP shapes](tests/shapes/README.md) by the
European Union (CC BY 4.0).
