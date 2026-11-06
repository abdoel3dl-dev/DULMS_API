from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from monitor.config import Settings
from monitor.gcal import sync_reminders
from monitor.models import AcademicItem
from monitor.reminders import ReminderSlot, build_reminders

TZ = ZoneInfo("Africa/Cairo")
SETTINGS = Settings(username="1", password="2")


def _now(hour=10, minute=0):
    return datetime(2026, 11, 6, hour, minute, tzinfo=TZ)


def _item(kind="assignment", *, hours_left=None, start=None, submitted=False, title="assign. 3"):
    now = _now()
    details = {"submitted": submitted}
    if start is None:
        start = now - timedelta(days=1)
    end = now + timedelta(hours=hours_left) if hours_left is not None else None
    return AcademicItem(
        kind=kind,
        uid="1",
        course_code="CSC213",
        course_name="Data Mining",
        title=title,
        start=start,
        end=end,
        details=details,
    )


def _times(slots):
    return [slot.start.strftime("%a %d %H:%M") for slot in slots]


def test_digest_is_twice_daily_and_lists_pending_work():
    now = _now()
    item = _item(hours_left=120)
    slots = build_reminders([item], SETTINGS, now)
    digests = [slot for slot in slots if slot.kind == "digest"]
    assert len(digests) == 6
    assert digests[0].start.hour == 19
    assert "pending work" in digests[0].description
    assert "CSC213 - assign. 3" in digests[0].description
    assert digests[0].summary == "DULMS: 1 pending task"


def test_no_digest_or_item_slots_for_submitted_work():
    now = _now()
    item = _item(hours_left=5, submitted=True)
    assert build_reminders([item], SETTINGS, now) == []


def test_assignment_escalates_and_finishes_every_thirty_minutes():
    now = _now()
    item = _item(hours_left=15.63)
    item.end = datetime(2026, 11, 7, 1, 38, tzinfo=TZ)
    slots = [slot for slot in build_reminders([item], SETTINGS, now) if slot.kind == "assignment"]
    times = _times(slots)
    assert "Fri 06 10:38" in times  # three-hourly once inside 24h
    assert "Fri 06 13:38" in times
    assert "Fri 06 19:38" in times  # hourly once inside 6h
    assert "Fri 06 22:38" in times
    assert "Fri 06 23:38" in times  # final 2h is critical even in quiet hours
    assert "Sat 07 00:08" in times
    assert "Sat 07 00:38" in times
    assert "Sat 07 01:08" in times
    assert "Sat 07 01:38" in times  # deadline itself
    final = [slot.start for slot in slots if slot.start >= datetime(2026, 11, 6, 23, 38, tzinfo=TZ)]
    assert all((b - a) == timedelta(minutes=30) for a, b in zip(final, final[1:]))


def test_assignment_far_away_has_no_item_slots():
    now = _now()
    item = _item(hours_left=120)
    slots = build_reminders([item], SETTINGS, now)
    assert all(slot.kind == "digest" for slot in slots)


def test_quiz_day_is_three_hourly_then_thirty_minutes():
    now = _now(6, 0)
    quiz = AcademicItem(
        kind="quiz",
        uid="q1",
        course_code="AI215",
        course_name="ML",
        title="Quiz_10",
        start=datetime(2026, 11, 6, 12, 0, tzinfo=TZ),
        end=datetime(2026, 11, 6, 12, 10, tzinfo=TZ),
        details={"submitted": False},
    )
    slots = [slot for slot in build_reminders([quiz], SETTINGS, now) if slot.kind == "quiz"]
    times = _times(slots)
    assert "Fri 06 07:00" not in times  # 07:00 is covered by the digest
    assert "Fri 06 10:00" in times
    assert "Fri 06 11:00" in times
    assert "Fri 06 11:30" in times


def test_quiz_final_hour_works_across_midnight():
    now = datetime(2026, 11, 6, 23, 0, tzinfo=TZ)
    quiz = AcademicItem(
        kind="quiz",
        uid="q1",
        course_code="AI215",
        course_name="ML",
        title="Quiz_10",
        start=datetime(2026, 11, 7, 0, 30, tzinfo=TZ),
        end=datetime(2026, 11, 7, 0, 40, tzinfo=TZ),
        details={"submitted": False},
    )
    slots = [slot for slot in build_reminders([quiz], SETTINGS, now) if slot.kind == "quiz"]
    times = _times(slots)
    assert "Fri 06 23:30" in times
    assert "Sat 07 00:00" in times


def test_exam_day_is_three_hourly_then_thirty_minutes():
    now = _now(6, 0)
    exam = AcademicItem(
        kind="exam",
        uid="e1",
        course_code="AI216",
        course_name="ML",
        title="Final",
        start=datetime(2026, 11, 6, 12, 0, tzinfo=TZ),
        end=datetime(2026, 11, 6, 14, 0, tzinfo=TZ),
        details={"room": "Hall A"},
    )
    slots = [slot for slot in build_reminders([exam], SETTINGS, now) if slot.kind == "exam"]
    times = _times(slots)
    assert "Fri 06 07:00" not in times  # 07:00 is covered by the digest
    assert "Fri 06 10:00" in times
    assert "Fri 06 11:00" in times
    assert "Fri 06 11:30" in times


class _Request:
    def __init__(self, result):
        self.result = result

    def execute(self):
        return self.result


class _Events:
    def __init__(self):
        self.created = []
        self.patched = []
        self.deleted = []

    def insert(self, **kwargs):
        self.created.append(kwargs)
        return _Request({"id": f"evt{len(self.created)}"})

    def patch(self, **kwargs):
        self.patched.append(kwargs)
        return _Request({"id": kwargs["eventId"]})

    def delete(self, **kwargs):
        self.deleted.append(kwargs)
        return _Request({})


class _Service:
    def __init__(self):
        self._events = _Events()

    def events(self):
        return self._events


def test_sync_reminders_creates_updates_and_deletes(monkeypatch):
    service = _Service()
    monkeypatch.setattr("monitor.gcal.calendar_service", lambda settings: service)
    now = _now()
    slot = ReminderSlot(
        key="assignment:1|2026-11-06T12:00:00+02:00",
        start=datetime(2026, 11, 6, 12, 0, tzinfo=TZ),
        end=datetime(2026, 11, 6, 12, 10, tzinfo=TZ),
        summary="Reminder: CSC213 - assign. 3 due in 13h",
        description="test",
        kind="assignment",
    )
    state = {}
    result = sync_reminders([slot], SETTINGS, state, now)
    assert result["created"] == 1
    assert state[slot.key]["event_id"] == "evt1"

    result = sync_reminders([slot], SETTINGS, state, now)
    assert result["unchanged"] == 1

    changed = ReminderSlot(
        key=slot.key,
        start=slot.start,
        end=slot.end,
        summary="Reminder: CSC213 - assign. 3 due in 12h",
        description="test",
        kind="assignment",
    )
    result = sync_reminders([changed], SETTINGS, state, now)
    assert result["updated"] == 1

    result = sync_reminders([], SETTINGS, state, now)
    assert result["deleted"] == 1
    assert state == {}
