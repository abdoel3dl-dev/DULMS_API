from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from monitor.alerts import current_digest_slot, evaluate_alerts, in_quiet_hours
from monitor.config import Settings
from monitor.models import AcademicItem

TZ = ZoneInfo("Africa/Cairo")
SETTINGS = Settings(username="1", password="2")


def _now(hour=10, minute=0):
    return datetime(2026, 10, 29, hour, minute, tzinfo=TZ)


def _assignment(hours_left, submitted=False, now=None, **extra):
    now = now or _now()
    details = {"submitted": submitted}
    details.update(extra)
    return AcademicItem(
        kind="assignment",
        uid="a1",
        course_code="CSC213",
        course_name="Data Mining",
        title="assign. 2",
        start=now - timedelta(days=2),
        end=now + timedelta(hours=hours_left),
        max_grade=4,
        details=details,
    )


def _quiz(start_in_hours, duration_minutes=5, submitted=False, now=None):
    now = now or _now()
    start = now + timedelta(hours=start_in_hours)
    return AcademicItem(
        kind="quiz",
        uid="q1",
        course_code="AI216",
        course_name="ML",
        title="Quiz_1",
        start=start,
        end=start + timedelta(minutes=duration_minutes),
        max_grade=5,
        details={"submitted": submitted},
    )


def _run(items, now=None, states=None, digest_last=None):
    now = now or _now()
    return evaluate_alerts(items, states or {}, now, SETTINGS, digest_last)


def test_far_assignment_waits_for_danger_zone():
    result = _run([_assignment(60)])
    assert result.alerts == []
    assert result.next_check_at is not None


def test_assignment_entering_danger_zone_alerts():
    result = _run([_assignment(36)])
    assert len(result.alerts) == 1
    assert result.alerts[0].priority == "normal"
    assert result.alerts[0].stage == "danger-48h"


def test_assignment_final_hours_are_critical_and_repeat():
    now = _now()
    result = _run([_assignment(1.5)], now=now)
    assert result.alerts[0].priority == "critical"
    state = result.states["assignment:a1"]
    assert state["next_alert_at"]
    next_at = datetime.fromisoformat(state["next_alert_at"])
    assert next_at <= now + timedelta(minutes=31)


def test_submitted_assignment_stops_alerts():
    result = _run([_assignment(1, submitted=True)])
    assert result.alerts == []
    assert result.states["assignment:a1"]["completed_at"]


def test_quiet_hours_defer_non_critical_alert():
    now = datetime(2026, 10, 29, 23, 45, tzinfo=TZ)
    assert in_quiet_hours(now, SETTINGS)
    result = _run([_assignment(5, now=now)], now=now)
    assert result.alerts == []
    assert result.states["assignment:a1"]["next_alert_at"].endswith("06:30:00+02:00")


def test_quiet_hours_allow_critical_alert():
    now = datetime(2026, 10, 29, 23, 45, tzinfo=TZ)
    result = _run([_assignment(1, now=now)], now=now)
    assert len(result.alerts) == 1
    assert result.alerts[0].priority == "critical"


def test_quiz_day_alerts_every_three_hours():
    now = _now(10, 0)
    result = _run([_quiz(5)], now=now)
    assert len(result.alerts) == 1
    state = result.states["quiz:q1"]
    next_at = datetime.fromisoformat(state["next_alert_at"])
    assert next_at == now + timedelta(hours=3)


def test_quiz_final_hour_escalates_to_thirty_minutes():
    now = _now(10, 0)
    result = _run([_quiz(0.5)], now=now)
    assert result.alerts[0].priority == "critical"
    next_at = datetime.fromisoformat(result.states["quiz:q1"]["next_alert_at"])
    assert next_at <= now + timedelta(minutes=30)


def test_quiz_live_alerted_once():
    now = _now(15, 2)
    item = _quiz(0, now=_now(15, 0))
    item.start = _now(15, 0)
    item.end = _now(15, 5)
    result = _run([item], now=now)
    assert result.alerts[0].stage == "live"
    again = _run([item], now=now + timedelta(minutes=2), states=result.states)
    assert again.alerts == []


def test_missed_assignment_alerts_once_after_deadline():
    now = _now(10, 0)
    item = _assignment(-1, now=now)
    result = _run([item], now=now)
    assert result.alerts[0].stage == "missed"
    again = _run([item], now=now + timedelta(minutes=30), states=result.states)
    assert again.alerts == []


def test_digest_slot_detection_and_consumption():
    now = datetime(2026, 10, 29, 7, 10, tzinfo=TZ)
    assert current_digest_slot(now, SETTINGS) is not None
    result = _run([_assignment(100)], now=now)
    assert result.digest_due is True
    result2 = _run([_assignment(100)], now=now, digest_last=result.digest_slot)
    assert result2.digest_due is False
