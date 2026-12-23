"""Save a summary of one patient as a PDF file."""
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from meddesk.access import record, require
from meddesk.appointments import PRIORITIES, STATUSES, list_appointments
from meddesk.clock import age_on, clinic_today, display_date
from meddesk.config import data_folder
from meddesk.database import connect
from meddesk.patients import GENDERS, allergy_summary, get_patient

FONT_FOLDER = Path(__file__).parent / "ui" / "fonts"
NOT_CLINICAL = "Demo with invented patients. Not for clinical use."

NORMAL = ParagraphStyle("normal", fontName="Atkinson", fontSize=10.5, leading=15)
BOLD = ParagraphStyle("bold", parent=NORMAL, fontName="Atkinson-Bold")
TITLE = ParagraphStyle("title", parent=BOLD, fontSize=20, leading=26)
HEADING = ParagraphStyle("heading", parent=BOLD, fontSize=13, leading=18,
                         spaceBefore=14, spaceAfter=4)


def paragraph(text: str, style: ParagraphStyle = NORMAL) -> Paragraph:
    """Create a paragraph that shows the text exactly as it is.

    ReportLab reads < and & as formatting, so they are escaped first.
    """
    return Paragraph(escape(text).replace("\n", "<br/>"), style)


def table(rows: list[list[str]], widths: list[float], header: bool = False) -> Table:
    """Create a table with a thin line under each row."""
    cells = [[paragraph(text, BOLD if (header and row == 0) or (not header and column == 0)
                        else NORMAL) for column, text in enumerate(line)]
             for row, line in enumerate(rows)]
    result = Table(cells, colWidths=widths, repeatRows=1 if header else 0)
    result.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, HexColor("#7F939B")),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
    ]))
    return result


def export_patient_pdf(patient_id: int) -> Path:
    """Write the summary to data/pdf/ and return its path."""
    require("save PDF", patient_id)
    patient = get_patient(patient_id)
    if patient is None:
        raise ValueError(f"Patient {patient_id} does not exist.")

    pdfmetrics.registerFont(TTFont("Atkinson", FONT_FOLDER / "AtkinsonHyperlegible-Regular.ttf"))
    pdfmetrics.registerFont(TTFont("Atkinson-Bold", FONT_FOLDER / "AtkinsonHyperlegible-Bold.ttf"))

    name = f"{patient['first_name']} {patient['last_name']}"
    birth_date = date.fromisoformat(patient["birth_date"])
    identity = f"{name}, born {display_date(birth_date)}, patient ID {patient_id}"
    allergies = allergy_summary(patient)

    def value(text: str | None) -> str:
        return text or "Not recorded"

    address = ", ".join(part for part in (
        patient["address"], patient["postcode"], patient["city"]) if part)
    contact = ", ".join(part for part in (
        patient["contact_name"], patient["contact_relation"], patient["contact_phone"]) if part)
    content = [
        paragraph(name, TITLE),
        paragraph(f"Patient summary of {display_date(clinic_today())}"),
        Spacer(1, 10),
        table([
            ["Patient ID", str(patient_id)],
            ["Birth date", f"{display_date(birth_date)} ({age_on(birth_date, clinic_today())} years)"],
            ["Allergy status", allergies],
            ["Gender", GENDERS[patient["gender"]]],
            ["Blood type", value(patient["blood_type"])],
            ["Phone", value(patient["phone"])],
            ["Email", value(patient["email"])],
            ["Address", value(address)],
            ["Insurance", value(patient["insurance"])],
            ["Doctor", value(patient["doctor_name"])],
            ["Emergency contact", value(contact)],
            ["Notes", value(patient["notes"])],
        ], [4.5 * cm, 12.5 * cm]),
        paragraph("Appointments", HEADING),
    ]
    rows = [["Date and time", "Type and doctor", "Status"]]
    for appointment in list_appointments(patient_id):
        start = datetime.fromisoformat(appointment["start_at"])
        rows.append([
            f"{display_date(start.date())} at {start:%H:%M}",
            f"{appointment['appointment_type']} with {appointment['doctor_name']}, "
            f"{appointment['department']}\n{appointment['reason'] or 'No reason recorded'}",
            f"{STATUSES[appointment['status']]}\n{PRIORITIES[appointment['priority']]}"])
    content.append(table(rows, [4.5 * cm, 9 * cm, 3.5 * cm], header=True) if len(rows) > 1
                   else paragraph("No appointments."))

    def draw_page_frame(canvas, document) -> None:
        """Repeat who this is on every page, because pages get separated."""
        canvas.saveState()
        canvas.setFont("Atkinson", 9)
        # A Paragraph wraps long text. drawString would run off the page.
        small = ParagraphStyle("small", parent=NORMAL, fontSize=9, leading=12)
        header = paragraph(f"{identity}. {allergies}".replace("\n", " "), small)
        _, height = header.wrap(17 * cm, 3 * cm)
        header.drawOn(canvas, 2 * cm, A4[1] - 1 * cm - height)
        canvas.drawString(2 * cm, 1.2 * cm, NOT_CLINICAL)
        canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {document.page}")
        canvas.restoreState()

    folder = data_folder() / "pdf"
    folder.mkdir(exist_ok=True)
    path = folder / f"patient-{patient_id}.pdf"  # no name in the file name
    SimpleDocTemplate(
        str(path), pagesize=A4, leftMargin=2 * cm - 6, rightMargin=2 * cm - 6,  # ReportLab adds 6 points inside
        topMargin=2.8 * cm, bottomMargin=2 * cm, title="Patient summary", author="MedDesk demo",
    ).build(content, onFirstPage=draw_page_frame, onLaterPages=draw_page_frame)
    with closing(connect()) as connection, connection:
        record(connection, "Saved PDF", patient_id)
    return path
