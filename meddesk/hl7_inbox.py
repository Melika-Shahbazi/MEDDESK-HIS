"""HL7 messages and MedDesk: receive into an inbox, accept or reject, and send.

A received message never changes a patient by itself. It waits until the
reception has compared it with the patient and accepted it.
"""
from contextlib import closing
from datetime import datetime

from meddesk.access import HL7_RECEIVER, record, require
from meddesk.clock import display_date
from meddesk.config import CLINIC_TIME_ZONE, hl7_destination
from meddesk.database import connect
from meddesk.demo_data import is_demo_patient
from meddesk.hl7_messages import (EVENTS, OWN_NAME, Hl7Error, build_ack, build_adt, read_ack,
                                  read_header, read_message, split_field)
from meddesk.hl7_network import send
from meddesk.patients import (change_patient, changed_fields, find_same_person, get_patient,
                              insert_patient, patient_data, patient_errors)


def now() -> str:
    return datetime.now(CLINIC_TIME_ZONE).isoformat(timespec="seconds")


# ---- Receiving. The network thread calls this, without a user. ----

def receive(raw: bytes) -> str:
    """Check one message, keep it in the inbox, and return the reply.

    AA means: understood and saved. It does not mean that the patient was
    changed. The reply is sent only after the message is really in the database.
    """
    header = {"application": "", "facility": "", "event": "", "control_id": "",
              "processing": "T", "version": "2.5"}
    try:
        text = raw.decode("utf-8", errors="replace").replace("\r\n", "\r").replace("\n", "\r")
        header = read_header(text)
        if header["charset"] not in ("", "ASCII", "UNICODE UTF-8") or "\ufffd" in text:
            raise Hl7Error("MedDesk reads UTF-8 only (MSH-18 = UNICODE UTF-8).", "103",
                           location="MSH^1^18")
        message = read_message(text)
        save_received(text, message)
        return build_ack(header)
    except Hl7Error as error:
        problem = error
    except Exception:  # our own fault, so the sender may try again later
        problem = Hl7Error("MedDesk has an internal problem. Try again later.", "207", "AR")
    try:
        with closing(connect()) as connection, connection:
            record(connection, "Refused HL7 message", detail=f"{problem.answer} {problem.code}",
                   user=HL7_RECEIVER)
    except Exception:
        pass  # the sender must get a reply, even when the database is not available
    return build_ack(header, problem)


def save_received(text: str, message: dict) -> None:
    """Put a message in the inbox. The same message sent twice is kept once."""
    peer = split_field(message["application"], 1) + " " + split_field(message["facility"], 1)
    with closing(connect()) as connection, connection:
        earlier = connection.execute(
            "SELECT text FROM hl7_message"
            " WHERE direction = 'in' AND peer = ? AND control_id = ?",
            (peer.strip(), message["control_id"])).fetchone()
        if earlier:
            if earlier["text"] == text:
                return  # the sender did not get our first reply: just say AA again
            raise Hl7Error("This control ID was already used for another message.", "205",
                           location="MSH^1^10")
        cursor = connection.execute(
            "INSERT INTO hl7_message (direction, at, peer, control_id, event, status, text)"
            " VALUES ('in', ?, ?, ?, ?, 'waiting', ?)",
            (now(), peer.strip(), message["control_id"],
             f"{message['type']}^{message['event']}", text))
        record(connection, "Received HL7 message", detail=f"message {cursor.lastrowid}",
               user=HL7_RECEIVER)


# ---- The inbox, for the reception ----

def list_messages(direction: str = "in", waiting_only: bool = False) -> list[dict]:
    """Return messages, newest first."""
    require("use HL7")
    query = "SELECT * FROM hl7_message WHERE direction = ?"
    if waiting_only:
        query += " AND status = 'waiting'"
    with closing(connect()) as connection:
        return [dict(row) for row in connection.execute(
            query + " ORDER BY message_id DESC LIMIT 200", (direction,))]


def known_patient(source: str, source_id: str) -> int | None:
    """Return the MedDesk number behind a number of another system."""
    with closing(connect()) as connection:
        if source == OWN_NAME:  # our own number comes back to us
            row = connection.execute("SELECT patient_id FROM patient WHERE patient_id = ?",
                                     (source_id,)).fetchone()
        else:
            row = connection.execute(
                "SELECT patient_id FROM hl7_link WHERE source = ? AND source_id = ?",
                (source, source_id)).fetchone()
    return row["patient_id"] if row else None


def review(message_id: int) -> dict:
    """Return what a message would do, so that a person can decide.

    kind      "new", "update" or "appointment"
    problem   why it cannot be accepted, or ""
    warnings  what the person must check
    """
    require("use HL7")
    with closing(connect()) as connection:
        row = connection.execute("SELECT * FROM hl7_message WHERE message_id = ?"
                                 " AND direction = 'in'", (message_id,)).fetchone()
    if row is None:
        raise ValueError(f"Message {message_id} does not exist.")
    message = read_message(row["text"])
    number = known_patient(message["source"], message["source_id"])
    patient = get_patient(number) if number is not None else None
    data, birth_date = message["data"], message["data"].get("birth_date")
    result = {**dict(row), "message": message, "patient": patient, "changes": {},
              "warnings": [], "problem": "", "meaning": EVENTS[message["type"]][message["event"]]}

    other_person = patient is not None and (
        birth_date is not None and birth_date.isoformat() != patient["birth_date"])
    if message["allergies"]:
        result["warnings"].append(
            f"The message lists allergies: {', '.join(message['allergies'])}. MedDesk does not "
            "copy them. Ask the patient, then record them with Edit.")

    if message["type"] == "SIU":
        result["kind"] = "appointment"
        if patient is None:
            result["problem"] = "This patient is not in MedDesk. Register them first."
        elif birth_date is None:
            result["problem"] = "The message has no birth date, so the patient cannot be checked."
        elif other_person:
            result["problem"] = ("The birth date in the message is different from patient "
                                 f"{number}. This can be another person.")
    elif patient is None:
        result["kind"] = "new"
        if message["source"] == OWN_NAME:  # do not give a second number to a wrong one
            result["problem"] = f"MedDesk has no patient with ID {message['source_id']}."
        else:
            result["data"] = {"gender": "unknown", **data, "allergy_status": "not_recorded"}
            result["problem"] = " ".join(patient_errors(result["data"]).values())
        if not result["problem"]:
            same = find_same_person(data["first_name"], data["last_name"], birth_date)
            if same:
                result["warnings"].append(
                    "MedDesk already has a patient with this name and birth date "
                    f"(ID {', '.join(map(str, same))}). Check that this is another person.")
    else:
        result["kind"] = "update"
        result["data"] = {**patient_data(patient), **data}
        result["problem"] = " ".join(patient_errors(result["data"]).values())
        if not result["problem"]:
            result["changes"] = changed_fields(patient, result["data"])
        if other_person or "last_name" in result["changes"]:
            result["warnings"].append("The name or birth date is different. "
                                      "Check that this is the same person.")
    return result


def decide(connection, message_id: int, status: str, patient_id: int | None) -> None:
    """Close a waiting message. Two windows cannot both decide."""
    cursor = connection.execute(
        "UPDATE hl7_message SET status = ?, patient_id = ?"
        " WHERE message_id = ? AND direction = 'in' AND status = 'waiting'",
        (status, patient_id, message_id))
    if cursor.rowcount != 1:
        raise ValueError("This message is not waiting any more.")
    record(connection, f"{status.capitalize()} HL7 message", patient_id, f"message {message_id}")


def accept(message_id: int, seen: dict) -> int:
    """Do what the message asks. Return the patient number.

    seen is the review that the person agreed with. If the patient was changed
    meanwhile, nothing happens. Everything is saved together, or not at all.
    """
    require("register patient")
    current = review(message_id)
    if current["problem"]:
        raise ValueError(current["problem"])
    if (current["kind"], current["changes"], current["patient"]) != (
            seen["kind"], seen["changes"], seen["patient"]):
        raise ValueError("The patient was changed meanwhile. Look at the message again.")
    message, detail = current["message"], f"HL7 message {message_id}"
    with closing(connect()) as connection, connection:
        if current["kind"] == "new":
            number = insert_patient(connection, current["data"], detail)
            connection.execute("INSERT INTO hl7_link VALUES (?, ?, ?)",
                               (message["source"], message["source_id"], number))
        else:
            number = current["patient"]["patient_id"]
            if current["kind"] == "update":
                change_patient(connection, number, current["data"], f"{detail}: ")
        decide(connection, message_id, "accepted", number)
    return number


def reject(message_id: int) -> None:
    """Put a message aside without doing what it asks. Its text is kept."""
    require("use HL7")
    with closing(connect()) as connection, connection:
        decide(connection, message_id, "rejected", None)


# ---- Sending ----

def check_can_send_hl7(patient_id: int) -> dict:
    """Return the patient if sending is allowed, or raise ValueError."""
    require("use HL7", patient_id)
    patient = get_patient(patient_id)
    if patient is None:
        raise ValueError(f"Patient {patient_id} does not exist.")
    host, _ = hl7_destination()
    if host not in ("127.0.0.1", "localhost") and not is_demo_patient(patient):
        raise ValueError("Only unchanged demo patients can be sent to another computer, "
                         "because the connection is not encrypted.")
    return patient


def last_sent(patient_id: int) -> dict | None:
    """Return the newest message sent about a patient."""
    require("use HL7", patient_id)
    with closing(connect()) as connection:
        row = connection.execute(
            "SELECT * FROM hl7_message WHERE direction = 'out' AND patient_id = ?"
            " ORDER BY message_id DESC LIMIT 1", (patient_id,)).fetchone()
    return dict(row) if row else None


def send_patient(patient_id: int) -> str:
    """Send an ADT message about a patient. Return what happened, in words.

    Raises ValueError with a message for the user when it was not accepted.
    """
    patient = check_can_send_hl7(patient_id)
    host, port = hl7_destination()
    peer = f"{host}:{port}"
    with closing(connect()) as connection:
        known_there = connection.execute(
            "SELECT 1 FROM hl7_message WHERE direction = 'out' AND peer = ?"
            " AND patient_id = ? AND status = 'sent'", (peer, patient_id)).fetchone()
    event = "A31" if known_there else "A28"  # update, or add
    text, control_id = build_adt(patient, event)
    read_message(text)  # never send what we would refuse ourselves

    # Saved before sending. If the program stops now, we still know about it.
    with closing(connect()) as connection, connection:
        message_id = connection.execute(
            "INSERT INTO hl7_message"
            " (direction, at, peer, control_id, event, status, patient_id, text)"
            " VALUES ('out', ?, ?, ?, ?, 'sending', ?, ?)",
            (now(), peer, control_id, f"ADT^{event}", patient_id, text)).lastrowid
        record(connection, "Sent HL7 message", patient_id, f"message {message_id} to {peer}")

    def finish(status: str) -> None:
        with closing(connect()) as connection, connection:
            connection.execute("UPDATE hl7_message SET status = ? WHERE message_id = ?",
                               (status, message_id))

    try:
        answer, reason = read_ack(send(text, (host, port)), control_id)
    except ConnectionRefusedError as error:
        finish("refused")
        raise ValueError(f"Nobody is listening on {peer}. Start the receiver on the page "
                         "HL7 messages, then send again.") from error
    except (OSError, ValueError) as error:
        finish("no answer")
        raise ValueError("There was no usable reply. The message may have arrived: check with "
                         "the receiver before you send it again.") from error
    if answer != "AA":
        finish("refused")
        raise ValueError(f"The receiver refused the message ({answer}): "
                         f"{reason or 'no reason given'}")
    finish("sent")
    return f"accepted by {peer} ({'update' if known_there else 'new person'}, reply AA)"


def describe_birth(message: dict) -> str:
    """Return the birth date in a message, for the screen."""
    birth_date = message["data"].get("birth_date")
    return f"Born {display_date(birth_date)}" if birth_date else "No birth date"
