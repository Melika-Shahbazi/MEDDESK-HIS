"""Write and read HL7 v2 messages. No network and no database here.

A message is text: one segment per line (separated by a carriage return),
fields separated by |, components by ^, repetitions by ~. MSH is the header,
PID the patient. Rules checked in the HL7 v2.5.1 standard, chapters 2 and 3.
"""
import uuid
from datetime import date, datetime

from hl7apy.exceptions import HL7apyException
from hl7apy.parser import parse_message

from meddesk.config import CLINIC_TIME_ZONE

OWN_NAME = "MEDDESK"
SEPARATORS = "^~\\&"
VERSIONS = ("2.4", "2.5", "2.5.1")

# What MedDesk understands: message type -> {event: meaning}
EVENTS = {
    "ADT": {"A01": "Admission", "A04": "Registration", "A08": "Update",
            "A28": "New person", "A31": "Update"},
    "SIU": {"S12": "New appointment"},
}
SEX_TO_HL7 = {"male": "M", "female": "F", "other": "O", "unknown": "U"}
SEX_FROM_HL7 = {"M": "male", "F": "female", "O": "other", "U": "unknown"}

# HL7 table 0357, error codes
ERROR_NAMES = {
    "101": "Required field missing", "102": "Data type error", "103": "Table value not found",
    "200": "Unsupported message type", "201": "Unsupported event code",
    "202": "Unsupported processing id", "203": "Unsupported version id",
    "205": "Duplicate key identifier", "207": "Application internal error",
}


class Hl7Error(ValueError):
    """Why a message is refused.

    answer is AE when the content is wrong. It is AR when this kind of message
    is not accepted at all, or when MedDesk itself has a problem.
    """

    def __init__(self, text: str, code: str, answer: str = "AE", location: str = ""):
        super().__init__(text)
        self.code, self.answer, self.location = code, answer, location


# ---- Writing ----

def escape(text: str | None) -> str:
    """Replace the separators in a text, so that a name cannot break the message."""
    result = (text or "").replace("\\", "\\E\\")  # first, because the others add this sign
    for sign, code in (("|", "F"), ("^", "S"), ("&", "T"), ("~", "R")):
        result = result.replace(sign, f"\\{code}\\")
    return " ".join(result.split())  # a line break would start a new segment


def unescape(text: str) -> str:
    """Turn \\F\\, \\S\\, \\T\\, \\R\\ and \\E\\ back into the signs they stand for."""
    signs = {"F": "|", "S": "^", "T": "&", "R": "~", "E": "\\"}
    parts = text.split("\\")
    # Every second part is between two backslashes, so it is a code.
    return "".join(signs.get(part, f"\\{part}\\") if position % 2 else part
                   for position, part in enumerate(parts))


def timestamp(moment: datetime | None = None) -> str:
    """Return a date and time with its offset, such as 20270111090000+0100."""
    return (moment or datetime.now(CLINIC_TIME_ZONE)).strftime("%Y%m%d%H%M%S%z")


def message_header(message_type: str, receiver: tuple[str, str], version: str = "2.5",
                   processing: str = "T") -> tuple[str, str]:
    """Return the MSH segment and its new control ID.

    Processing ID T means training: MedDesk is a demo, never production.
    """
    control_id = uuid.uuid4().hex[:20]  # HL7 2.5 allows 20 characters
    application, facility = receiver
    return "|".join([
        "MSH", SEPARATORS, OWN_NAME, "DEMO", application, facility, timestamp(), "",
        message_type, control_id, processing, version, "", "", "", "", "",
        "UNICODE UTF-8"]), control_id


def build_adt(patient: dict, event: str) -> tuple[str, str]:
    """Build an ADT message about a patient. Return the text and its control ID.

    event is A28 (add a person) or A31 (update a person). A04 would say that a
    visit starts, which is not the case.
    """
    def phone(number: str | None) -> str:
        return f"^PRN^PH^^^^^^^^^{escape(number)}" if number else ""

    header, control_id = message_header(f"ADT^{event}^ADT_A05", ("RECEIVER", "DEMO"))
    email = f"^NET^Internet^{escape(patient['email'])}" if patient["email"] else ""
    address = "^".join([escape(patient["address"]), "", escape(patient["city"]), "",
                        escape(patient["postcode"])]).rstrip("^")
    pid = [""] * 14  # pid[3] is PID-3, and so on
    pid[0], pid[1] = "PID", "1"
    pid[3] = f"{patient['patient_id']}^^^{OWN_NAME}^MR"  # MR: medical record number
    pid[5] = f"{escape(patient['last_name'])}^{escape(patient['first_name'])}^^^^^L"  # L: legal name
    pid[7] = patient["birth_date"].replace("-", "")
    pid[8] = SEX_TO_HL7[patient["gender"]]
    pid[11] = address
    pid[13] = "~".join(part for part in (phone(patient["phone"]), email) if part)
    segments = [header, f"EVN||{timestamp()}", "|".join(pid)]
    if patient["contact_name"]:  # NK1: next of kin, here the emergency contact
        segments.append(f"NK1|1|^{escape(patient['contact_name'])}"
                        f"|^{escape(patient['contact_relation'])}||{phone(patient['contact_phone'])}")
    segments.append("PV1||N")  # N: no visit
    return "\r".join(segments) + "\r", control_id


def build_ack(header: dict, error: Hl7Error | None = None) -> str:
    """Build the reply to a message: AA, or AE or AR with the reason.

    MSA-2 repeats the sender's control ID. That is how the sender knows which
    message the reply is about.
    """
    version = header["version"] if header["version"] in VERSIONS else "2.5"
    event = f"^{escape(header['event'])}^ACK" if header["event"] else ""
    msh, _ = message_header(f"ACK{event}", (header["application"], header["facility"]), version,
                            header["processing"] if header["processing"] in ("P", "T", "D") else "T")
    segments = [msh, f"MSA|{error.answer if error else 'AA'}|{header['control_id']}"]
    if error and version != "2.4":  # this form of ERR is new in version 2.5
        segments.append(f"ERR||{error.location}|{error.code}^{ERROR_NAMES[error.code]}^HL70357|E"
                        f"||||{escape(str(error))}")
    return "\r".join(segments) + "\r"


# ---- Reading ----

def split_field(field: str, number: int) -> str:
    """Return component 1, 2, 3... of a field, without escape codes."""
    parts = field.split("^")
    # & separates smaller parts, such as "van" from a family name.
    return unescape(parts[number - 1].split("&")[0]).strip() if number <= len(parts) else ""


def read_header(text: str) -> dict:
    """Read MSH, also of a message that is wrong further on: the reply needs it."""
    fields = text.split("\r", 1)[0].split("|")
    if fields[0] != "MSH" or len(fields) < 2:
        raise Hl7Error("This is not an HL7 v2 message: it does not start with MSH.", "101")
    fields += [""] * (18 - len(fields))
    # MSH-1 is the separator itself, so MSH-3 is at position 2.
    return {
        "separators": fields[1], "application": fields[2], "facility": fields[3],
        "type": split_field(fields[8], 1), "event": split_field(fields[8], 2),
        "control_id": fields[9], "processing": split_field(fields[10], 1),
        "version": split_field(fields[11], 1), "charset": fields[17],
    }


def check_header(header: dict) -> None:
    """Refuse what MedDesk does not accept. These refusals are AR, except the last ones."""
    if header["type"] not in EVENTS:
        raise Hl7Error("MedDesk accepts ADT and SIU messages only.", "200", "AR", "MSH^1^9")
    if header["event"] not in EVENTS[header["type"]]:
        raise Hl7Error(f"MedDesk does not know the event {header['event'] or '(none)'}.",
                       "201", "AR", "MSH^1^9")
    if header["processing"] not in ("T", "D"):  # P is production: real patients
        raise Hl7Error("This is a demo. It accepts training messages only (MSH-11 = T).",
                       "202", "AR", "MSH^1^11")
    if header["version"] not in VERSIONS:
        raise Hl7Error(f"MedDesk accepts HL7 versions {', '.join(VERSIONS)}.",
                       "203", "AR", "MSH^1^12")
    if not header["control_id"] or len(header["control_id"]) > 50:
        raise Hl7Error("The control ID is missing or too long.", "101", location="MSH^1^10")
    if header["separators"] != SEPARATORS:
        raise Hl7Error("MedDesk accepts the usual separators only.", "102", location="MSH^1^2")


def find_segments(element, name: str) -> list:
    """Find a segment at any depth.

    In an SIU message PID is inside a group, so message.pid is empty there.
    """
    found = []
    for child in element.children:
        if child.classname == "Group":
            found.extend(find_segments(child, name))
        elif child.name == name:
            found.append(child)
    return found


def field_text(segment, number: int) -> str:
    """Return a field as raw text. Repetitions are separated by ~."""
    fields = getattr(segment, f"{segment.name.lower()}_{number}")
    return "~".join(field.to_er7() for field in fields)


def name_in_text(text: str) -> str:
    """Return the patient's name for a list, without checking the whole message."""
    for segment in text.split("\r"):
        fields = segment.split("|")
        if fields[0] == "PID" and len(fields) > 5:
            name = fields[5].split("~")[0]
            return f"{split_field(name, 2)} {split_field(name, 1)}".strip()
    return "No name"


def read_time(text: str) -> datetime | None:
    """Read an HL7 date and time. Without an offset it is clinic time."""
    digits, sign, offset = text, "", ""
    for mark in "+-":
        if mark in text:
            digits, sign, offset = text.partition(mark)
    digits = digits.split(".")[0]
    try:
        moment = datetime.strptime(digits[:12].ljust(12, "0") if len(digits) >= 8 else "", "%Y%m%d%H%M")
        if sign:
            moment = datetime.strptime(f"{moment:%Y%m%d%H%M}{sign}{offset}", "%Y%m%d%H%M%z")
            return moment.astimezone(CLINIC_TIME_ZONE)
    except ValueError:
        return None
    return moment.replace(tzinfo=CLINIC_TIME_ZONE)


def read_patient_data(pid, contacts: list) -> dict:
    """Return the fields of patients.add_patient() that the message mentions.

    HL7 makes a difference between an empty field (do not change it: it is not
    in the result) and "" in quotes (delete it: None in the result).
    """
    data = {}

    def put(name: str, field: str, value: str) -> None:
        if field == '""' or value == '""':
            data[name] = None
        elif value:
            data[name] = value

    name = field_text(pid, 5).split("~")[0]
    put("last_name", name, split_field(name, 1))
    put("first_name", name, split_field(name, 2))
    birth = read_time(field_text(pid, 7)[:8])
    if birth:
        data["birth_date"] = birth.date()
    sex = field_text(pid, 8)
    if sex and sex != '""':
        data["gender"] = SEX_FROM_HL7.get(sex, "unknown")
    address = field_text(pid, 11).split("~")[0]
    for name, component in (("address", 1), ("city", 3), ("postcode", 5)):
        put(name, address, split_field(address, component))
    for entry in field_text(pid, 13).split("~"):
        if "@" in split_field(entry, 4):
            put("email", entry, split_field(entry, 4))
        else:  # component 12 is the whole number, component 1 its old place
            put("phone", entry, split_field(entry, 12) or split_field(entry, 1))
    if contacts:
        person, relation = field_text(contacts[0], 2), field_text(contacts[0], 3)
        put("contact_name", person,
            " ".join(part for part in (split_field(person, 2), split_field(person, 1)) if part))
        put("contact_relation", relation, split_field(relation, 2) or split_field(relation, 1))
        number = field_text(contacts[0], 5)
        put("contact_phone", number, split_field(number, 12) or split_field(number, 1))
    return data


def read_appointment(message) -> dict:
    """Return what an SIU message says about the appointment, for the screen."""
    schedule = find_segments(message, "SCH")[0]
    timing, reason = field_text(schedule, 11), field_text(schedule, 7)
    start = split_field(timing, 4)
    services = find_segments(message, "AIS")
    if not start and services:
        start = field_text(services[0], 4)
    people = find_segments(message, "AIP")
    doctor = field_text(people[0], 3) if people else ""
    return {
        "start": read_time(start),
        "reason": split_field(reason, 2) or split_field(reason, 1),
        "doctor": f"{split_field(doctor, 3)} {split_field(doctor, 2)}".strip(),
    }


def read_message(text: str) -> dict:
    """Read a whole message, or raise Hl7Error with the reason to refuse it."""
    header = read_header(text)
    check_header(header)
    try:
        message = parse_message(text)
        message.validate()  # required segments and fields, for this version
    except (HL7apyException, ValueError, AttributeError, KeyError, IndexError, TypeError) as error:
        code = "101" if "required" in str(error).lower() else "102"
        raise Hl7Error(f"The message is not valid HL7: {error}", code) from error

    people = find_segments(message, "PID")
    if len(people) != 1:
        raise Hl7Error("The message must be about exactly one patient.", "101", location="PID")
    pid = people[0]
    # PID-3 can hold several numbers. MR is the medical record number.
    numbers = [entry for entry in field_text(pid, 3).split("~")
               if split_field(entry, 1) not in ("", '""')]
    if not numbers:
        raise Hl7Error("The patient ID is missing.", "101", location="PID^1^3")
    number = next((entry for entry in numbers if split_field(entry, 5) == "MR"), numbers[0])
    source = split_field(number, 4) or split_field(header["facility"], 1) or split_field(
        header["application"], 1)
    if not source:
        raise Hl7Error("Nothing says which system gave the patient ID.", "101", location="PID^1^3")
    data = read_patient_data(pid, find_segments(message, "NK1"))
    if not data.get("last_name"):
        raise Hl7Error("The name of the patient is missing.", "101", location="PID^1^5")

    allergies = []
    for segment in find_segments(message, "AL1"):
        code = field_text(segment, 3)
        allergies.append(split_field(code, 2) or split_field(code, 1))
    return {
        **header, "source": source, "source_id": split_field(number, 1), "data": data,
        "allergies": allergies,
        "appointment": read_appointment(message) if header["type"] == "SIU" else None,
    }


def read_ack(text: str, control_id: str) -> tuple[str, str]:
    """Read a reply. Return (AA, AE or AR, explanation)."""
    segments = {line.split("|")[0]: line.split("|") for line in text.split("\r") if line}
    answer = segments.get("MSA", [])
    if len(answer) < 3 or answer[1] not in ("AA", "AE", "AR", "CA", "CE", "CR"):
        raise ValueError("The reply is not a valid HL7 acknowledgment.")
    if answer[2] != control_id:
        raise ValueError("The reply is about another message.")
    error = segments.get("ERR", []) + [""] * 9
    reason = unescape(error[8]) or split_field(error[3], 2) or (
        unescape(answer[3]) if len(answer) > 3 else "")
    return answer[1].replace("C", "A", 1), reason
