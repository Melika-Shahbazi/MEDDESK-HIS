# MedDesk HIS

[![tests](https://github.com/Melika-Shahbazi/MEDDESK-HIS/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/Melika-Shahbazi/MEDDESK-HIS/actions/workflows/tests.yml)

A small hospital information system for the desktop. It connects one patient record to
the main health data standards: **FHIR R4, HL7 v2 and DICOM**. It can also export a
pseudonymized dataset for research.

> **Not for clinical use.** This is a portfolio demo. Every patient, doctor and
> clinic in it is invented.

![Reception: the patient list, the open patient with allergies in red, and the appointments](docs/images/patients.png)

## What it does

| Area | What you can do |
|---|---|
| **FHIR R4** | Search, import and send patients. Exports are checked against the official schema. |
| **HL7 v2** | Send and receive patient messages. A person accepts each change. |
| **DICOM** | CT viewer with brightness presets. Warns if a scan belongs to someone else. |
| **Data reuse** | Pseudonymized dataset with a data dictionary, metadata and a privacy risk check. |
| **Access** | Four roles, automatic lock, and an audit log that the application cannot change. |
| **Daily work** | Registration, booking without double bookings, clinical notes, PDF summary. |

| HL7 inbox: what would change | Scan of another patient: hidden, with a warning |
|---|---|
| ![HL7 message with a new phone number, before and after](docs/images/hl7-inbox.png) | ![Warning: the files say patient 1, but patient 2 is open](docs/images/scan-warning.png) |

![CT viewer with a calculated head phantom](docs/images/scan-viewer.png)

## The main idea: the right patient

Most choices protect against one mistake, acting on the wrong person:

- A card with name, birth date, ID and allergies stays on top of the patient.
- Patients with similar names, also ones that only sound alike, get a warning.
- Allergies have three states. "Not recorded" never looks like "no allergies".
- Every slice of a scan is compared with the open patient.
- An ID from another hospital counts only together with that hospital's name.
- Each function checks the role of the user. Hidden buttons are only a help.

More in [docs/design.md](docs/design.md) (diagram, choices, all limits) and
[docs/database.md](docs/database.md) (tables).

**Built with** Python, PySide6 (Qt), SQLite, pydicom, hl7apy and pytest.

## Try it

You need Python 3.13.

```bash
git clone https://github.com/Melika-Shahbazi/MEDDESK-HIS.git
cd MEDDESK-HIS
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python -m meddesk.demo_data   # add 20 invented patients
python -m meddesk.demo_users  # create 4 accounts and show their passwords once
python -m meddesk.demo_scans  # create 3 invented CT scans
python -m meddesk             # open the application
```

Log in as `reception`, `ada` (doctor), `alma` (patient) or `admin`. Lost a password?
`python -m meddesk.demo_users --reset` makes new ones.

<details>
<summary>More commands and settings</summary>

```bash
python -m pytest                 # run the tests (no internet needed)
python -m meddesk.demo_hl7       # send 5 invented HL7 messages to the open application
python -m meddesk.fhir_export    # write FHIR files to data/fhir/
python -m meddesk.reuse_export   # write the pseudonymized dataset to data/reuse/
```

To try HL7: log in as `reception`, open **HL7**, press **Start receiver**, and
run `demo_hl7` in a second terminal. Two messages are wrong on purpose, to show the
replies AE and AR.

| Setting (environment variable) | Meaning | Default |
|---|---|---|
| `MEDDESK_DATA` | Folder for the database and exports | `data/` |
| `MEDDESK_FHIR_SERVER` | Address of the FHIR R4 server | `https://hapi.fhir.org/baseR4` |
| `MEDDESK_HL7_PORT` | Port where HL7 messages arrive | `2575` |
| `MEDDESK_HL7_SEND_TO` | Where HL7 messages are sent, as `host:port` | this application |

</details>

The default FHIR server is public: everyone can read what is sent there. Search only
for invented names.

## Limits

- The database and the HL7 connection are not encrypted.
- Not tested with a real hospital system, or with a screen reader.
- The metadata follows HealthDCAT-AP, a draft. **Compliance is not claimed.**
- Pseudonymized data is still personal data under the GDPR.

[All limits](docs/design.md#limits)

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
[Figtree](meddesk/ui/fonts/OFL.txt) font by The Figtree Project Authors
(SIL Open Font License), the [FHIR R4 schema](meddesk/standards/README.md) by HL7
(CC0), and the [HealthDCAT-AP and DCAT-AP shapes](tests/shapes/README.md) by the
European Union (CC BY 4.0).

Pictures and app icon: made for this project.
