# Database

One SQLite file, `meddesk.db`, in the data folder: `data/` in the project, or
the folder named by the `MEDDESK_DATA` environment variable. The tables are
defined in `meddesk/schema.sql`.

```
doctor 1 ---- n patient          (the patient's usual doctor, optional)
doctor 1 ---- n appointment
patient 1 --- n appointment
patient 1 --- n fhir_link        (the same patient on a FHIR server)
```

| Choice | Reason |
|---|---|
| The patient number is a plain counter | It reveals no birth date or gender, and is never used twice |
| Allergies have three states: `not_recorded`, `none_known`, `recorded` | An empty field must never look like "no allergies" |
| Start and end times include the UTC offset (Europe/Brussels) | FHIR requires it, and it stays correct when the clocks change |
| A trigger refuses two appointments of one doctor at the same time | The rule holds even if a screen forgets to check |
| Gender and appointment status use FHIR R4 codes | An export needs no translation |
| Foreign keys are turned on for every connection | SQLite ignores them otherwise |
| The department belongs to the doctor | It is stored once, so it cannot contradict itself |

All data is invented. This is a portfolio demo, not for clinical use.
