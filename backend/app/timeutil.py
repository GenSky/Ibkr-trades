"""IBKR timestamp handling.

IBKR Flex reports emit dates/times in several formats depending on query
configuration ("yyyyMMdd;HHmmss", "yyyy-MM-dd HH:mm:ss", ...) and express
them in the statement's configured timezone (usually US Eastern) unless an
explicit offset is present.

The journal's calendar bucket is the America/Los_Angeles local date of the
execution. A date is NEVER derived by truncating a UTC timestamp — the aware
timestamp is converted to Pacific time first, then the date is taken.
"""

from __future__ import annotations

import datetime as dt
import re
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")
UTC = dt.UTC

_TZ_ABBREV = {
    "EST": "America/New_York",
    "EDT": "America/New_York",
    "CST": "America/Chicago",
    "CDT": "America/Chicago",
    "MST": "America/Denver",
    "MDT": "America/Denver",
    "PST": "America/Los_Angeles",
    "PDT": "America/Los_Angeles",
    "UTC": "UTC",
    "GMT": "UTC",
}

_DATE_FORMATS = ("%Y%m%d", "%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y")


def parse_date(raw: str | None) -> dt.date | None:
    """Parse a date-only field like reportDate/settleDate."""
    if not raw:
        return None
    raw = str(raw).strip()
    for fmt in _DATE_FORMATS:
        try:
            return dt.datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def parse_datetime(raw: str | None, assume_tz: str = "America/New_York") -> dt.datetime | None:
    """Parse an IBKR date/dateTime string into an aware datetime.

    Handles: "20260315;093015", "20260315 093015", "2026-03-15 09:30:15",
    "2026-03-15;09:30:15", ISO-8601 with offset, optional trailing tz
    abbreviation ("... EST"), and date-only values (treated as midday in the
    assumed timezone so DST edges can't flip the local date).
    """
    if not raw:
        return None
    s = str(raw).strip()

    tz = ZoneInfo(assume_tz)
    m = re.search(r"\s+([A-Z]{2,4})$", s)
    if m and m.group(1) in _TZ_ABBREV:
        tz = ZoneInfo(_TZ_ABBREV[m.group(1)])
        s = s[: m.start()].strip()

    # Date-only values first (fromisoformat would parse "20260315" as midnight;
    # midday keeps DST edges from flipping the local date).
    for fmt in ("%Y%m%d", "%Y-%m-%d"):
        try:
            parsed = dt.datetime.strptime(s, fmt).replace(hour=12)
            return parsed.replace(tzinfo=tz)
        except ValueError:
            continue

    # ISO-8601 with explicit offset
    try:
        parsed = dt.datetime.fromisoformat(s)
        if parsed.tzinfo is not None:
            return parsed
        return parsed.replace(tzinfo=tz)
    except ValueError:
        pass

    s2 = s.replace(";", " ").replace(",", " ")
    for fmt in (
        "%Y%m%d %H%M%S",
        "%Y%m%d %H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H%M%S",
        "%m/%d/%Y %H:%M:%S",
        "%Y%m%d",
        "%Y-%m-%d",
    ):
        try:
            parsed = dt.datetime.strptime(" ".join(s2.split()), fmt)
            if fmt in ("%Y%m%d", "%Y-%m-%d"):
                parsed = parsed.replace(hour=12)  # date-only: midday, DST-safe
            return parsed.replace(tzinfo=tz)
        except ValueError:
            continue
    return None


def to_utc(aware: dt.datetime) -> dt.datetime:
    return aware.astimezone(UTC)


def to_pacific(aware: dt.datetime) -> dt.datetime:
    return aware.astimezone(PACIFIC)


def pacific_date(aware: dt.datetime) -> dt.date:
    """The Pacific-local calendar date of an aware timestamp."""
    return aware.astimezone(PACIFIC).date()
