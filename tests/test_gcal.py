from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from monitor.config import Settings
from monitor.gcal import _event_body, _event_times, _status
from monitor.models import AcademicItem

TZ = ZoneInfo("Africa/Cairo")
SETTINGS = Settings(username="1", password="2")
NOW = datetime(2026, 10, 29, 10, 0, tzinfo=TZ)


def _item(kind="assignment", submitted=False, **details):
    start = NOW + timedelta(hours=5)
    details.setdefault("submitted", submitted)
    return AcademicItem(
        kind=kind,
        uid="x1",
        course_code="CSC213",
        course_name="Data Mining",
        title="assign. 2",
        start=start,
        end=start + timedelta(minutes=30),
        details=details,
    )


def test_assignment_event_is_a_thirty_minute_block_ending_at_deadline():
    item = _item()
    start, end = _event_times(item)
    assert end == item.end
    assert end - start == timedelta(minutes=30)


def test_active_assignment_has_escalating_popups():
    item = _item()
    assert _status(item, NOW) == "active"
    body = _event_body(item, SETTINGS, _event_times(item), NOW)
    assert body["summary"].startswith("Due: ")
    assert [r["minutes"] for r in body["reminders"]["overrides"]] == [1440, 360, 120, 60, 30]
    assert "colorId" not in body


def test_submitted_event_is_green_and_quiet():
    item = _item(submitted=True)
    assert _status(item, NOW) == "submitted"
    body = _event_body(item, SETTINGS, _event_times(item), NOW)
    assert body["summary"].startswith("Done: ")
    assert body["colorId"] == "2"
    assert body["reminders"]["overrides"] == []


def test_missed_event_is_red_and_quiet():
    item = _item()
    later = item.end + timedelta(hours=1)
    assert _status(item, later) == "missed"
    body = _event_body(item, SETTINGS, _event_times(item), later)
    assert body["summary"].startswith("MISSED: ")
    assert body["colorId"] == "11"
    assert body["reminders"]["overrides"] == []


def test_quiz_keeps_window_and_quiz_reminders():
    item = _item(kind="quiz")
    assert _event_times(item) == (item.start, item.end)
    body = _event_body(item, SETTINGS, _event_times(item), NOW)
    assert body["summary"].startswith("Quiz: ")
    assert [r["minutes"] for r in body["reminders"]["overrides"]] == [120, 60, 30, 10, 0]
