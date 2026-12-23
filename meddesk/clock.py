"""Dates and times with the clinic's time zone."""
from datetime import date, datetime, time

from meddesk.config import CLINIC_TIME_ZONE


def clinic_timestamp(day: date, at: time) -> str:
    """Return a clinic date and time as text with its UTC offset.

    Example: 11 Jan 2027 at 09:00 -> "2027-01-11T09:00:00+01:00".
    The offset is +01:00 in winter and +02:00 in summer. FHIR requires it.
    """
    moment = datetime.combine(day, at, tzinfo=CLINIC_TIME_ZONE)
    return moment.isoformat(timespec="seconds")


def clinic_today() -> date:
    """Return today's date at the clinic, wherever the computer is."""
    return datetime.now(CLINIC_TIME_ZONE).date()
