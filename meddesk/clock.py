"""Dates and times with the clinic's time zone."""
from datetime import date, datetime, time, timedelta, timezone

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


def clinic_period(day: date, start: time, minutes: int) -> tuple[str, str]:
    """Return the start and end of an appointment as text with UTC offsets.

    The minutes are added in UTC, so the length stays right on the nights
    when the clocks change.
    """
    begin = datetime.combine(day, start, tzinfo=CLINIC_TIME_ZONE)
    end = begin.astimezone(timezone.utc) + timedelta(minutes=minutes)
    end = end.astimezone(CLINIC_TIME_ZONE)
    return begin.isoformat(timespec="seconds"), end.isoformat(timespec="seconds")
