-- MedDesk database schema (SQLite).
-- Coded values use the FHIR R4 codes, so an export needs no translation.

CREATE TABLE IF NOT EXISTS doctor (
    doctor_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name  TEXT NOT NULL,
    last_name   TEXT NOT NULL,
    department  TEXT NOT NULL,
    email       TEXT
);

-- patient_id is a plain counter: it reveals nothing about the person.
-- AUTOINCREMENT means the number of a deleted patient is never used again.
CREATE TABLE IF NOT EXISTS patient (
    patient_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name      TEXT NOT NULL,
    last_name       TEXT NOT NULL,
    birth_date      TEXT NOT NULL CHECK (birth_date IS date(birth_date)),  -- YYYY-MM-DD
    gender          TEXT NOT NULL
                    CHECK (gender IN ('male', 'female', 'other', 'unknown')),
    blood_type      TEXT,
    phone           TEXT,
    email           TEXT,
    address         TEXT,
    city            TEXT,
    postcode        TEXT,  -- text, because a postcode can start with 0
    insurance       TEXT,
    notes           TEXT,
    contact_name     TEXT,  -- emergency contact
    contact_relation TEXT,
    contact_phone    TEXT,
    doctor_id       INTEGER REFERENCES doctor (doctor_id),

    -- Allergies have three states. The default is "not recorded", so a
    -- forgotten field never looks like "no allergies".
    allergy_status  TEXT NOT NULL DEFAULT 'not_recorded'
                    CHECK (allergy_status IN ('not_recorded', 'none_known', 'recorded')),
    allergies       TEXT,  -- one allergy per line, only when status is 'recorded'

    -- The list must be filled in when the status is 'recorded', and absent
    -- otherwise. char(32, 9, 10, 13) is space, tab and the line breaks.
    CHECK (
        (allergy_status = 'recorded'
            AND allergies IS NOT NULL
            AND trim(allergies, char(32, 9, 10, 13)) <> '')
        OR (allergy_status <> 'recorded' AND allergies IS NULL)
    )
);

CREATE TABLE IF NOT EXISTS appointment (
    appointment_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id       INTEGER NOT NULL REFERENCES patient (patient_id),
    doctor_id        INTEGER NOT NULL REFERENCES doctor (doctor_id),
    status           TEXT NOT NULL DEFAULT 'booked'
                     CHECK (status IN ('pending', 'booked', 'fulfilled', 'cancelled', 'noshow')),
    priority         TEXT NOT NULL DEFAULT 'routine'
                     CHECK (priority IN ('routine', 'urgent', 'emergency')),
    appointment_type TEXT NOT NULL,
    -- Local time with its UTC offset, for example 2027-01-11T09:00:00+01:00.
    -- The pattern refuses a time without an offset.
    start_at         TEXT NOT NULL
                     CHECK (start_at GLOB '????-??-??T??:??:??[+-]??:??'
                            AND datetime(start_at) IS NOT NULL),
    end_at           TEXT NOT NULL
                     CHECK (end_at GLOB '????-??-??T??:??:??[+-]??:??'
                            AND datetime(end_at) IS NOT NULL),
    reason           TEXT,
    notes            TEXT,

    -- datetime() converts both to UTC before comparing them.
    CHECK (datetime(end_at) > datetime(start_at))
);

-- A doctor cannot have two appointments at the same time. Two periods overlap
-- when each one starts before the other ends. Cancelled and missed appointments
-- do not count. A trigger is needed because CHECK sees only one row.
CREATE TRIGGER IF NOT EXISTS no_double_booking_on_insert
BEFORE INSERT ON appointment
WHEN NEW.status NOT IN ('cancelled', 'noshow') AND EXISTS (
    SELECT 1 FROM appointment AS other
    WHERE other.doctor_id = NEW.doctor_id
      AND other.status NOT IN ('cancelled', 'noshow')
      AND datetime(other.start_at) < datetime(NEW.end_at)
      AND datetime(other.end_at) > datetime(NEW.start_at))
BEGIN
    SELECT RAISE(ABORT, 'double booking');
END;

CREATE TRIGGER IF NOT EXISTS no_double_booking_on_update
BEFORE UPDATE ON appointment
WHEN NEW.status NOT IN ('cancelled', 'noshow') AND EXISTS (
    SELECT 1 FROM appointment AS other
    WHERE other.doctor_id = NEW.doctor_id
      AND other.appointment_id <> NEW.appointment_id
      AND other.status NOT IN ('cancelled', 'noshow')
      AND datetime(other.start_at) < datetime(NEW.end_at)
      AND datetime(other.end_at) > datetime(NEW.start_at))
BEGIN
    SELECT RAISE(ABORT, 'double booking');
END;

-- Which patient is which record on a FHIR server. The primary key stops the
-- same record from being imported twice.
CREATE TABLE IF NOT EXISTS fhir_link (
    server      TEXT NOT NULL,  -- address of the server
    server_id   TEXT NOT NULL,  -- the patient's id on that server
    patient_id  INTEGER NOT NULL REFERENCES patient (patient_id),
    PRIMARY KEY (server, server_id),
    UNIQUE (server, patient_id)
);

-- Indexes make the two most common lookups fast.
CREATE INDEX IF NOT EXISTS appointment_by_patient ON appointment (patient_id);
CREATE INDEX IF NOT EXISTS appointment_by_doctor ON appointment (doctor_id, start_at);

-- People who can log in. A doctor account belongs to one doctor, and a patient
-- account to one patient. The other roles belong to neither.
CREATE TABLE IF NOT EXISTS user (
    user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,  -- Rita and rita are the same
    full_name     TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('reception', 'doctor', 'patient', 'admin')),
    password_hash TEXT NOT NULL,  -- salted scrypt hash, never the password
    active        INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    doctor_id     INTEGER UNIQUE REFERENCES doctor (doctor_id),
    patient_id    INTEGER UNIQUE REFERENCES patient (patient_id),
    CHECK ((role = 'doctor') = (doctor_id IS NOT NULL)),
    CHECK ((role = 'patient') = (patient_id IS NOT NULL))
);

-- Wrong passwords per username, to slow down guessing. Also for names that do
-- not exist, so that the waiting time does not reveal which names do.
CREATE TABLE IF NOT EXISTS failed_login (
    username  TEXT NOT NULL COLLATE NOCASE,
    failed_at REAL NOT NULL  -- seconds since 1970
);

-- Who did what, and when. patient_id has no foreign key on purpose: a refused
-- attempt to open a number that does not exist must be recorded too.
CREATE TABLE IF NOT EXISTS audit_log (
    entry_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    at         TEXT NOT NULL,  -- local time with its UTC offset
    user_id    INTEGER REFERENCES user (user_id),  -- empty for a command or an unknown name
    username   TEXT NOT NULL,
    action     TEXT NOT NULL,
    patient_id INTEGER,
    detail     TEXT
);

-- What a doctor wrote about a patient.
CREATE TABLE IF NOT EXISTS clinical_note (
    note_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patient (patient_id),
    doctor_id  INTEGER NOT NULL REFERENCES doctor (doctor_id),
    written_at TEXT NOT NULL,
    text       TEXT NOT NULL CHECK (trim(text, char(32, 9, 10, 13)) <> '')
);

-- The audit log and the notes can only grow. A correction is a new note.
CREATE TRIGGER IF NOT EXISTS audit_log_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'the audit log cannot be changed'); END;
CREATE TRIGGER IF NOT EXISTS audit_log_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'the audit log cannot be changed'); END;
CREATE TRIGGER IF NOT EXISTS clinical_note_no_update BEFORE UPDATE ON clinical_note
BEGIN SELECT RAISE(ABORT, 'a clinical note cannot be changed'); END;
CREATE TRIGGER IF NOT EXISTS clinical_note_no_delete BEFORE DELETE ON clinical_note
BEGIN SELECT RAISE(ABORT, 'a clinical note cannot be changed'); END;

CREATE INDEX IF NOT EXISTS audit_log_by_patient ON audit_log (patient_id);
CREATE INDEX IF NOT EXISTS clinical_note_by_patient ON clinical_note (patient_id);

-- Which scan was filed under which patient. The images stay in DICOM files, in
-- the folder scans/ of the data folder. The patient ID inside those files can
-- differ from patient_id here: the viewer compares them and warns.
CREATE TABLE IF NOT EXISTS scan (
    scan_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id  INTEGER NOT NULL REFERENCES patient (patient_id),
    folder      TEXT NOT NULL UNIQUE,  -- name of a folder in scans/
    description TEXT NOT NULL,
    modality    TEXT NOT NULL,         -- DICOM code, such as CT
    taken_on    TEXT NOT NULL CHECK (taken_on IS date(taken_on))
);
CREATE INDEX IF NOT EXISTS scan_by_patient ON scan (patient_id);

-- HL7 v2 messages, received and sent, with their full text.
CREATE TABLE IF NOT EXISTS hl7_message (
    message_id INTEGER PRIMARY KEY AUTOINCREMENT,
    direction  TEXT NOT NULL CHECK (direction IN ('in', 'out')),
    at         TEXT NOT NULL,
    peer       TEXT NOT NULL,  -- the sender, or the address it was sent to
    control_id TEXT NOT NULL,  -- MSH-10, chosen by the sender
    event      TEXT NOT NULL,  -- such as ADT^A28
    status     TEXT NOT NULL CHECK (status IN (
                   'waiting', 'accepted', 'rejected',           -- received
                   'sending', 'sent', 'refused', 'no answer')), -- sent
    patient_id INTEGER REFERENCES patient (patient_id),
    text       TEXT NOT NULL,
    -- A sender that got no reply sends the same message again: keep it once.
    UNIQUE (direction, peer, control_id)
);

-- Which patient is which number in another system.
CREATE TABLE IF NOT EXISTS hl7_link (
    source     TEXT NOT NULL,  -- who gave the number (PID-3, component 4)
    source_id  TEXT NOT NULL,
    patient_id INTEGER NOT NULL REFERENCES patient (patient_id),
    PRIMARY KEY (source, source_id)
);
