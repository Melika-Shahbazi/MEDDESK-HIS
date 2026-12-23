# MedDesk HIS

A small hospital information system for the desktop, built to practice health
data standards: FHIR R4, HL7 v2, DICOM, data reuse and safe patient identification.

> **Not for clinical use.** This is a portfolio demo. Every patient, doctor and
> clinic in it is invented.

![Patient list, with a hospital wristband that shows name, birth date, ID and allergies](docs/images/patients.png)

## What it does

- **Login by role.** Reception registers and books, a doctor sees their own
  patients and writes notes, a patient sees only their own appointments, and an
  admin manages accounts. The screen locks after 5 minutes without activity.
- **Audit log** of who opened or changed which patient, and of refused attempts.
- **Patient list** with search, details and appointments. A "wristband" at the
  top always shows who is open: name, birth date, age, ID and allergies.
- **Registration, editing and booking**, with each error next to its field. An edit
  shows every change, before and after, and asks for confirmation. A doctor cannot
  be booked twice at the same time. Cancelled appointments stay in the record.
- **DICOM viewer** for the patient's own doctors: slices, brightness presets and what
  the files say. If a scan carries another patient's ID, a warning comes first and
  the images stay hidden until the doctor asks for them.
- **PDF summary** with the patient and the allergies on every page.
- **HL7 v2 messages** over MLLP. Reception sends the open patient as an ADT message,
  and receives ADT and SIU messages in an inbox. An update shows the values before and
  after. Nothing changes until a person accepts the message.
- **FHIR R4 client**: search patients on a FHIR server, import one, or send an
  invented one. Problems are explained in plain English.
- **FHIR export** of patients, allergies and appointments, checked against the
  official R4 schema before anything is written.
- **Data reuse export**: a pseudonymized dataset with a data dictionary, a
  privacy risk check and a metadata record.

![A doctor's own patients, with clinical notes](docs/images/doctor.png)

![Inbox: an HL7 message with a new phone number, before and after](docs/images/hl7-inbox.png)

![CT viewer with a calculated head phantom](docs/images/scan-viewer.png)

![Warning: the scan belongs to another patient](docs/images/scan-warning.png)

![Audit log, for the admin only](docs/images/audit-log.png)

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
python -m meddesk.demo_users  # create 4 accounts and show their passwords once
python -m meddesk.demo_scans  # create 3 invented CT scans
python -m meddesk             # open the application
```

The accounts are `reception`, `ada` (doctor), `alma` (patient) and `admin`. The
passwords are random. Lost one? `python -m meddesk.demo_users --reset` makes new ones.

Other commands:

```bash
python -m pytest                 # run the tests (no internet needed)
python -m meddesk.demo_hl7       # send 5 invented HL7 messages to the open application
python -m meddesk.fhir_export    # write FHIR files to data/fhir/
python -m meddesk.reuse_export   # write the pseudonymized dataset to data/reuse/
```

| Setting (environment variable) | Meaning | Default |
|---|---|---|
| `MEDDESK_DATA` | Folder for the database and exports | `data/` |
| `MEDDESK_FHIR_SERVER` | Address of the FHIR R4 server | `https://hapi.fhir.org/baseR4` |
| `MEDDESK_HL7_PORT` | Port where HL7 messages arrive | `2575` |
| `MEDDESK_HL7_SEND_TO` | Where HL7 messages are sent, as `host:port` | this application |

To try HL7: log in as `reception`, open **HL7 messages**, press **Start receiver**, and run
`python -m meddesk.demo_hl7` in a second terminal. Two of its messages are wrong on
purpose, to show the replies AE and AR.

The default FHIR server is a public test server: everyone can read what is sent
there, and its records come from strangers. Search only for invented names.

## How it is built

```mermaid
flowchart TD
    UI["Window (PySide6)<br>meddesk/ui"] --> P["Patients, appointments, notes<br>patients.py, appointments.py, notes.py"]
    UI --> IMG["Scans<br>scans.py"]
    IMG --> A
    UI --> H["HL7 inbox and sending<br>hl7_inbox.py, hl7_messages.py"]
    H --> P
    H --> A
    H <--> M["MLLP connection<br>hl7_network.py"]
    M <--> O[("Other systems")]
    IMG <--> D[("DICOM files<br>data/scans")]
    UI --> U["Accounts and login<br>users.py"]
    P --> A["Role check and audit log<br>access.py"]
    U --> A
    T --> A
    A --> DB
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
- **Permissions in the logic.** Every function checks the role before it reads or
  changes anything. Hidden buttons are only a help. The tests call each function as
  each role and check what is refused.
- **Passwords.** Only salted scrypt hashes are stored, with the minimum settings of
  the OWASP cheat sheet. After 5 wrong passwords there is a 1 minute wait. The
  answer never says whether a username exists.
- **History stays.** The database refuses to change or delete an audit line or a
  clinical note. A correction is a new note.
- **Scans.** Stored numbers are converted to Hounsfield units before the brightness
  is applied. Slices are sorted by their position in the body, not by file name. The
  letters R and L come from the file. The patient ID is checked in every slice.
- **HL7 replies.** A reply repeats the sender's control ID. AA means understood and
  saved, AE means wrong content, AR means this kind of message is not accepted. The
  reply is sent only after the message is in the database.
- **HL7 identity.** A number counts only together with the system that gave it: number
  77 of another clinic is another person. Allergies in a message are shown, not copied.
- **Rules in the database.** Foreign keys and checks refuse wrong data, whichever
  screen sends it. Appointment times include their UTC offset.
- **Public server, invented data only.** The application sends only patients from
  its own demo list, and marks them with the FHIR label for test data.
- **Pseudonymized is not anonymous.** The reuse export has random keys, birth
  year and appointment month only. It is still personal data under the GDPR, and
  its report says how many patients are unique.

## Limits

- The login protects the application, not the file: the database is not encrypted.
  Someone who can open the file, or run the commands, can read everything.
- Users cannot choose their own password yet. The admin sees a new one once.
- There is no emergency access for a doctor who is not the patient's own doctor.
- Doctors cannot edit allergies. Only reception can.
- The metadata record has all the mandatory fields of HealthDCAT-AP Release 9 (a
  draft), checked with the official rules after correcting one broken rule in
  them. I did not check that every code in it, such as the health category,
  exists in the official EU lists. **Compliance is not claimed.**
- The viewer shows gray CT series with one file per slice, and is not for diagnosis.
  It cannot receive scans from a hospital archive (PACS) yet. The demo scans are
  calculated from simple shapes, and were not checked with a DICOM validator.
- HL7: only the events ADT A01, A04, A08, A28, A31 and SIU S12, versions 2.4 to 2.5.1,
  UTF-8. An SIU message does not book by itself. MLLP has no encryption and no login, so
  the receiver accepts messages from this computer only. Not tested with a real
  hospital system.
- The schema check covers structure and codes, not every FHIR rule.
- The privacy risk check looks at two columns only.
- Not tested with a screen reader, or on Windows and Linux.

**Next:** sending and receiving scans (DICOM network), and automatic tests on GitHub.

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
