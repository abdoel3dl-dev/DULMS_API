from datetime import datetime
from zoneinfo import ZoneInfo

from monitor.dates import human_delta, parse_portal_date, parse_portal_datetime

TZ = ZoneInfo("Africa/Cairo")


def test_parse_assignment_datetime():
    parsed = parse_portal_datetime("Oct 30, 2026 at 04:01 PM", TZ)
    assert parsed is not None
    assert parsed.strftime("%Y-%m-%d %H:%M") == "2026-10-30 16:01"
    assert parsed.tzinfo is not None


def test_parse_quiz_datetime():
    parsed = parse_portal_datetime("Oct 27, 2026 at 10:00 PM", TZ)
    assert parsed is not None
    assert parsed.hour == 22


def test_parse_aspnet_ms_date():
    parsed = parse_portal_datetime("/Date(1793044732420)/", TZ)
    assert parsed is not None
    assert parsed.astimezone(ZoneInfo("UTC")).year == 2026


def test_parse_absence_date():
    parsed = parse_portal_date("Mon, 21/09/2026", TZ)
    assert parsed is not None
    assert (parsed.year, parsed.month, parsed.day) == (2026, 9, 21)


def test_human_delta():
    now = datetime(2026, 10, 29, 7, 0, tzinfo=TZ)
    later = datetime(2026, 10, 30, 16, 1, tzinfo=TZ)
    assert human_delta(later, now).startswith("in 1d")
    assert human_delta(datetime(2026, 10, 28, 7, 0, tzinfo=TZ), now) == "1d ago"
