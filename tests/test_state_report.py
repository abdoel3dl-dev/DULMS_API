from datetime import datetime
from zoneinfo import ZoneInfo

from monitor.config import Settings
from monitor.models import AbsenceInfo, AcademicItem
from monitor.report import build_report
from monitor.state import StateStore

TZ = ZoneInfo("Africa/Cairo")


def test_state_roundtrip(tmp_path):
    settings = Settings(username="1", password="2", state_path=tmp_path / "state.json")
    store = StateStore(settings)
    state = store.load()
    state["initialized"] = True
    state["items"] = {"assignment:1": {"uid": "1", "kind": "assignment"}}
    store.save(state)
    reloaded = StateStore(settings).load()
    assert reloaded["initialized"] is True
    assert "assignment:1" in reloaded["items"]


def test_report_contains_core_sections():
    settings = Settings(username="1", password="2")
    now = datetime(2026, 10, 29, 7, 0, tzinfo=TZ)
    item = AcademicItem(
        kind="assignment",
        uid="1",
        course_code="CSC213",
        course_name="Data Mining",
        title="assign. 2",
        end=datetime(2026, 10, 30, 16, 1, tzinfo=TZ),
        max_grade=4,
    )
    report = build_report(
        settings=settings,
        profile={"name": "Student", "student_id": "1", "level": 2},
        semester="Fall 2026-2027",
        changes=[],
        items=[item],
        absences={"CSC214": AbsenceInfo(code="CSC214", name="Networks", absent=1, attended=4, ratios=["1/5"])},
        warnings=0,
        now=now,
        errors=[],
        calendar_result={"created": 1, "updated": 0, "unchanged": 0},
        reminder_result={"created": 2, "updated": 0, "unchanged": 1, "deleted": 0, "upcoming": 3},
    )
    assert "DULMS Monitor Report" in report
    assert "PENDING WORK (NOT SUBMITTED)" in report
    assert "UPCOMING" in report
    assert "CSC213 - assign. 2 - due Fri, 30 Oct 2026 04:01 PM (in 1d 9h)" in report
    assert "due due" not in report
    assert "ABSENCES" in report
    assert "CSC214: 1 absent of 5 recorded" in report
    assert "GOOGLE CALENDAR" in report
    assert "REMINDERS (GOOGLE CALENDAR)" in report
    assert "3 upcoming" in report
