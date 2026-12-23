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
