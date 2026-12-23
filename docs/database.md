# Database

One SQLite file, `meddesk.db`, in the data folder: `data/` in the project, or
the folder named by the `MEDDESK_DATA` environment variable. The tables are
defined in `meddesk/schema.sql`.

```
doctor 1 ---- n patient          (the patient's usual doctor, optional)
doctor 1 ---- n appointment
patient 1 --- n appointment
patient 1 --- n fhir_link        (the same patient on a FHIR server)
patient 1 --- n scan             (the images are DICOM files in scans/)
patient 1 --- n hl7_link         (the same patient in another system)
patient 1 --- n hl7_message      (empty until a received message is accepted)
patient 1 --- n clinical_note n --- 1 doctor
user 1 ------ n audit_log
user ---------- one doctor, one patient, or neither (depends on the role)
failed_login                     (wrong passwords of the last 15 minutes)
```

| Choice | Reason |
|---|---|
| The patient number is a plain counter | It reveals no birth date or gender, and is never used twice |
| Allergies have three states: `not_recorded`, `none_known`, `recorded` | An empty field must never look like "no allergies" |
| Start and end times include the UTC offset (Europe/Brussels) | FHIR requires it, and it stays correct when the clocks change |
| A trigger refuses two appointments of one doctor at the same time | The rule holds even if a screen forgets to check |
| Triggers refuse to change or delete an audit line or a clinical note | The history cannot be rewritten from the application |
| Scans stay in files, and the table says whose they are | The patient ID inside the files can differ: the viewer compares both |
| A received HL7 message waits with a status, next to its full text | A person decides, and the original can be read again |
| Sender and control ID are unique together | A message that is sent again is kept once |
| `audit_log.patient_id` is not a foreign key | An attempt to open a number that does not exist is recorded too |
| Accounts are disabled, never deleted | The audit log must still say who it was |
| A user row says which doctor or patient it belongs to | The role decides, and a CHECK keeps role and link consistent |
| Gender and appointment status use FHIR R4 codes | An export needs no translation |
| Foreign keys are turned on for every connection | SQLite ignores them otherwise |
| The department belongs to the doctor | It is stored once, so it cannot contradict itself |

All data is invented. This is a portfolio demo, not for clinical use.
