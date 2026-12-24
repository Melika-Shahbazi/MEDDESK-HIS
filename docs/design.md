# Design

How MedDesk is built, why, and what it cannot do. The tables are in
[database.md](database.md).

## Parts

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

## Design choices

- **Three allergy states.** Not recorded, none known, or a list. An empty field
  never looks like "no allergies", on screen or in FHIR.
- **The right patient.** Patient numbers are neutral counters. Sending and
  importing ask for confirmation by name. Only a highlighted row can be imported.
- **Similar names.** Two patients get "Similar name, check ID" when both their names match,
  nearly match, or sound alike (Soundex). The same warning appears while registering.
  Names are compared with all patients. A doctor sees that a similar name exists, but
  nothing about who it is if that patient is not theirs. The idea comes from the [SAFER guide on patient
  identification](https://healthit.gov/wp-content/uploads/2025/01/Safer-Guide-6.-Patient-Identification-Final.pdf),
  the limits of the rule are my choice.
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
- Similar names: Soundex was made for English names. It does not compare names in
  other alphabets by sound.
- The schema check covers structure and codes, not every FHIR rule.
- The privacy risk check looks at two columns only.
- Used by hand on macOS only. The automatic tests also run on Linux. Not tested on
  Windows, or with a screen reader.

## More screens

![Login](images/login.png)

![A patient's own page, in dark mode](images/dark-mode.png)

![A doctor's own patients, with clinical notes](images/doctor.png)

![Booking: times that are taken cannot be chosen](images/booking.png)

![Search on a public FHIR test server](images/fhir-search.png)

![Audit log, for the admin only](images/audit-log.png)
