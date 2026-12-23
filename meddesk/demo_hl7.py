"""Play another hospital system: send invented HL7 messages to MedDesk.

Run:  python -m meddesk.demo_hl7
First start the receiver in MedDesk, on the page HL7 messages.

Two of the five messages are wrong on purpose, to show the replies AE and AR.
"""
from contextlib import closing

from meddesk.config import hl7_port
from meddesk.database import connect, create_tables
from meddesk.hl7_network import send


def message(event: str, control_id: str, *segments: str, processing: str = "T") -> str:
    header = (f"MSH|^~\\&|DEMOLAB|DEMOCLINIC|MEDDESK|DEMO|20261223100000+0100||{event}"
              f"|{control_id}|{processing}|2.5||||||UNICODE UTF-8")
    return "\r".join([header, *segments]) + "\r"


def demo_messages(celia_id: int) -> list[tuple[str, str]]:
    """Return (what it is, message). The text is fixed, so a second run adds nothing."""
    person = ("PID|1||C-77^^^DEMOCLINIC^MR||Demovisitor^Vera^^^^^L||19850612|F|||"
              "77 Example Street^^Demo City^^0000||^PRN^PH^^^^^^^^^{phone}")
    event = "EVN||20261223100000+0100"
    return [
        ("New person, with an allergy", message(
            "ADT^A28^ADT_A05", "DEMO-1", event, person.format(phone="+00 000 00 00 77"),
            "PV1||N", "AL1|1||^Penicillin")),
        ("The same person with a new phone number", message(
            "ADT^A31^ADT_A05", "DEMO-2", event, person.format(phone="+00 000 00 00 99"),
            "PV1||N")),
        ("Appointment for Celia Demostone", message(
            "SIU^S12^SIU_S12", "DEMO-3",
            "SCH|1^DEMOLAB|||||BOOKED|^Follow-up of test results||||^^^20270201100000+0100^"
            "20270201103000+0100|||||^Demodesk^Rita||||^Demodesk^Rita|||||Booked",
            f"PID|1||{celia_id}^^^MEDDESK^MR||Demostone^Celia||19720229|F",
            "RGS|1", "AIP|1||^Demoheart^Ada")),
        ("No patient ID (wrong on purpose)", message(
            "ADT^A28^ADT_A05", "DEMO-4", event, "PID|1||^^^DEMOCLINIC^MR||Demonobody^Nora", "PV1||N")),
        ("Marked as production (wrong on purpose)", message(
            "ADT^A28^ADT_A05", "DEMO-5", event, person.format(phone=""), "PV1||N",
            processing="P")),
    ]


def main() -> None:
    create_tables()
    with closing(connect()) as connection:
        row = connection.execute("SELECT patient_id FROM patient WHERE last_name = 'Demostone'"
                                 " AND first_name = 'Celia'").fetchone()
    if row is None:
        raise SystemExit("Add the demo people first: python -m meddesk.demo_data")
    for title, text in demo_messages(row["patient_id"]):
        try:
            reply = send(text, ("127.0.0.1", hl7_port()))
        except (OSError, ValueError) as error:
            raise SystemExit(f"No reply ({error}). Start the receiver in MedDesk, on the page "
                             "HL7 messages.")
        print(f"\n{title}")
        for line in reply.rstrip("\r").split("\r")[1:]:  # without the header
            print(f"  {line}")


if __name__ == "__main__":
    main()
