"""Dates and times with the clinic's time zone."""
import re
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


# Fixed names: strftime("%b") would change with the computer's language.
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December")


def display_date(day: date) -> str:
    """Return a date that nobody can misread, such as "05 Apr 1990"."""
    return f"{day.day:02} {MONTHS[day.month - 1]} {day.year}"


DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def display_day(day: date) -> str:
    """Return a date with its weekday, which reveals a wrong date."""
    return f"{DAYS[day.weekday()]} {display_date(day)}"


def short_day(day: date) -> str:
    """Return a date with a short weekday, such as "Fri 08 Jan 2027"."""
    return f"{DAYS[day.weekday()][:3]} {display_date(day)}"


def display_time(timestamp: str) -> str:
    """Return a saved date and time, such as "11 Jan 2027 at 09:00"."""
    moment = datetime.fromisoformat(timestamp)
    return f"{display_date(moment.date())} at {moment:%H:%M}"


def age_on(birth_date: date, day: date) -> int:
    """Return the age in full years on a given day."""
    birthday_still_to_come = (day.month, day.day) < (birth_date.month, birth_date.day)
    return day.year - birth_date.year - birthday_still_to_come  # True counts as 1


def parse_date(text: str) -> date | None:
    """Read a typed date: day, month, year. Return None if it is not a date.

    Accepts 05 04 1990, 5/4/1990, 05.04.1990, 05-04-1990 and 05 Apr 1990. The
    year needs four digits, so that 26 cannot mean both 1926 and 2026.
    """
    parts = re.fullmatch(r"(\d{1,2})[ /.-]+(\d{1,2}|[A-Za-z]{3})[ /.-]+([0-9]{4})", text.strip())
    if not parts:
        return None
    day, month, year = parts.groups()
    if month.title() in MONTHS:
        month = MONTHS.index(month.title()) + 1
    try:
        return date(int(year), int(month), int(day))
    except ValueError:  # such as 30 February, or an unknown month name
        return None
