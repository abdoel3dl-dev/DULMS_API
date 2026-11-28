from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from monitor.diff import compute_changes
from monitor.models import AbsenceInfo, AcademicItem, PortalNotification

TZ = ZoneInfo("Africa/Cairo")
NOW = datetime(2026, 10, 29, 7, 0, tzinfo=TZ)


def _item(**overrides):
    base = dict(
        kind="assignment",
        uid="18830",
        course_code="CSC213",
        course_name="Data Mining",
        title="assign. 2",
        start=NOW - timedelta(days=2),
        end=NOW + timedelta(days=1),
        max_grade=4,
    )
    base.update(overrides)
    return AcademicItem(**base)


def _run(**overrides):
    params = dict(
        items=[_item()],
        previous_items={},
        absences={},
        previous_absences={},
        notifications=[],
        seen_notifications=[],
        messages=[],
        seen_messages=[],
        warnings_now=0,
        warnings_before=0,
        now=NOW,
        tz=TZ,
        window_days=2,
        baseline=False,
    )
    params.update(overrides)
    return compute_changes(**params)


def test_new_item_detected():
    changes = _run()
    assert any(change.kind == "new_item" for change in changes)


def test_baseline_suppresses_new_items_but_keeps_deadlines():
    changes = _run(baseline=True)
    assert not any(change.kind == "new_item" for change in changes)
    assert any(change.kind == "deadline" for change in changes)


def test_grade_posting_detected():
    previous = {_item().key: _item().to_state()}
    changes = _run(previous_items=previous, items=[_item(grade=4)])
    assert any(change.kind == "grade" for change in changes)


def test_new_grades_book_row_detected():
    changes = _run(
        grades=[{"key": "grade-1", "values": ["Digital Logic", "18", "20"]}],
        previous_grades={},
    )
    grade_changes = [change for change in changes if change.kind == "grade"]
    assert grade_changes and "Digital Logic" in grade_changes[0].body


def test_deadline_today_is_critical():
    item = _item(end=NOW + timedelta(hours=3))
    changes = _run(items=[item])
    today = [change for change in changes if change.kind == "deadline_today"]
    assert today and today[0].severity == "critical"


def test_absence_increase_detected():
    previous = {"CSC213": {"absent": 1, "attended": 3, "ratios": ["1/5"]}}
    current = {"CSC213": AbsenceInfo(code="CSC213", name="Data Mining", absent=2, attended=3, ratios=["2/5"])}
    changes = _run(previous_absences=previous, absences=current)
    absence = [change for change in changes if change.kind == "absence"]
    assert absence and "+1" in absence[0].title


def test_new_notification_detected():
    notification = PortalNotification(
        notification_id="1",
        text="Added QuizQuiz_3",
        sender="Dr. X",
        date=NOW,
    )
    changes = _run(notifications=[notification], seen_notifications=[])
    assert any(change.kind == "notification" for change in changes)


def test_seen_notification_ignored():
    notification = PortalNotification(notification_id="1", text="Added Quiz", sender="Dr. X", date=NOW)
    changes = _run(notifications=[notification], seen_notifications=["1"])
    assert not any(change.kind == "notification" for change in changes)


def test_assignment_calendar_event_is_due_block():
    from monitor.gcal import _event_times
    item = _item()
    start, end = _event_times(item)
    assert end == item.end
    assert (end - start).total_seconds() == 1800
