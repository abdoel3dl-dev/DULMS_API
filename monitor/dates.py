"""Date parsing helpers for the various formats exposed by the DULMS portal."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

_PORTAL_FORMATS = (
    "%b %d, %Y at %I:%M %p",
    "%b %d, %Y at %I:%M:%S %p",
    "%B %d, %Y at %I:%M %p",
    "%b %d, %Y %I:%M %p",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%S.%f",
    "%Y-%m-%d",
    "%d/%m/%Y",
)

_MS_DATE = re.compile(r"/Date\((-?\d+)(?:[+-]\d+)?\)/")


def parse_portal_datetime(value: Optional[str], tz: ZoneInfo) -> Optional[datetime]:
    """Parse a portal date string into an aware datetime in ``tz``.

    Handles strings such as ``"Oct 30, 2026 at 04:01 PM"``, ISO-ish values and
    ASP.NET ``/Date(1793044732420)/`` payloads.
    """
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None

    ms_match = _MS_DATE.search(text)
    if ms_match:
        try:
            dt = datetime.fromtimestamp(int(ms_match.group(1)) / 1000, tz=timezone.utc)
            return dt.astimezone(tz)
        except (ValueError, OSError):
            return None

    for fmt in _PORTAL_FORMATS:
        try:
            dt = datetime.strptime(text, fmt)
            return dt.replace(tzinfo=tz)
        except ValueError:
            continue

    if text.endswith("Z"):
        try:
            return datetime.fromisoformat(text[:-1] + "+00:00").astimezone(tz)
        except ValueError:
            return None

    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    return dt.astimezone(tz)


def parse_portal_date(value: Optional[str], tz: ZoneInfo) -> Optional[datetime]:
    """Parse a date-only portal value such as ``"Mon, 21/09/2026"``."""
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%a, %d/%m/%Y", "%d/%m/%Y", "%Y-%m-%d", "%b %d, %Y"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=tz)
        except ValueError:
            continue
    return parse_portal_datetime(text, tz)


def format_local(dt: Optional[datetime], tz: ZoneInfo, fmt: str = "%a, %d %b %Y %I:%M %p") -> str:
    if dt is None:
        return ""
    return dt.astimezone(tz).strftime(fmt)


def human_delta(target: Optional[datetime], now: datetime) -> str:
    """Return a short human readable delta such as ``"in 3h 20m"`` or ``"2d ago"``."""
    if target is None:
        return ""
    seconds = int((target - now).total_seconds())
    future = seconds >= 0
    seconds = abs(seconds)
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes and not days:
        parts.append(f"{minutes}m")
    if not parts:
        parts.append("now")
    prefix = "in " if future else ""
    suffix = "" if future else " ago"
    return prefix + " ".join(parts) + suffix


def iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() if dt else None


def from_iso(value: Optional[str], tz: ZoneInfo) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    return dt.astimezone(tz)
