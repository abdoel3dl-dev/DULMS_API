"""Human readable report generation for WhatsApp and repository artifacts."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Optional
from zoneinfo import ZoneInfo

from .alerts import Alert
from .config import Settings
from .dates import format_local, human_delta
from .models import AbsenceInfo, AcademicItem, Change


def _item_due(item: AcademicItem, now: datetime, tz: ZoneInfo) -> str:
    if item.kind == "exam" and item.start:
        when = item.start
        label = "starts"
    elif item.end:
        when = item.end
        label = "due"
    elif item.start:
        when = item.start
        label = "opens"
    else:
        return "time not published"
    return f"{label} {format_local(when, tz)} ({human_delta(when, now)})"


def _render_change(change: Change) -> List[str]:
    lines = [f"- {change.title}"]
    if change.body:
        lines.append(f"  {change.body}")
    return lines


def build_report(
    *,
    settings: Settings,
    profile: Dict[str, object],
    semester: str,
    changes: List[Change],
    items: List[AcademicItem],
    grades: Optional[List[dict]] = None,
    absences: Dict[str, AbsenceInfo],
    warnings: int,
    now: datetime,
    errors: Iterable[str] = (),
    calendar_result: Optional[Dict[str, int]] = None,
    reminder_result: Optional[Dict[str, int]] = None,
    baseline: bool = False,
) -> str:
    tz = settings.timezone
    grades = grades or []
    lines: List[str] = []
    lines.append(f"DULMS Monitor Report - {format_local(now, tz, '%a, %d %b %Y %I:%M %p')} (Cairo)")
    name = profile.get("name") or "Student"
    student_id = profile.get("student_id") or settings.username
    level = profile.get("level")
    faculty = profile.get("faculty")
    meta = [str(student_id)]
    if level:
        meta.append(f"Level {level}")
    if faculty:
        meta.append(str(faculty))
    if semester:
        meta.append(semester)
    lines.append(f"{name} | " + " | ".join(meta))
    lines.append("")

    if baseline:
        lines.append("FIRST RUN - baseline established. No 'new item' alerts were kept for existing data.")
        lines.append("")

    inbox_changes = [c for c in changes if c.kind in {"notification", "message"}]
    work_changes = [
        c for c in changes if c.kind not in {"notification", "message", "deadline", "deadline_today"}
    ]

    pending_horizon = now + timedelta(days=settings.pending_horizon_days)
    overdue_floor = now - timedelta(days=3)
    pending = [
        item
        for item in items
        if item.kind in {"assignment", "quiz"}
        and not item.submitted
        and item.end is not None
        and overdue_floor <= item.end <= pending_horizon
    ]
    pending.sort(key=lambda item: item.end)

    lines.append("PENDING WORK (NOT SUBMITTED)")
    if pending:
        for item in pending:
            overdue = item.end < now
            marker = "[OVERDUE] " if overdue else ""
            lines.append(f"- {marker}{item.label} - {_item_due(item, now, tz)}")
    else:
        lines.append("- Nothing pending.")
    lines.append("")

    lines.append("CHANGES SINCE LAST CHECK")
    if work_changes:
        for change in work_changes:
            lines.extend(_render_change(change))
    elif not baseline:
        lines.append("- No changes.")
    else:
        lines.append("- Baseline run.")
    lines.append("")

    lines.append("GRADES BOOK (READ-ONLY)")
    lines.append(f"- {len(grades)} grade rows currently visible.")
    lines.append("- New or changed rows are reported above.")
    lines.append("")

    nearby = []
    horizon = now + timedelta(days=settings.deadline_window_days)
    for item in items:
        moment = item.start if item.kind == "exam" and item.start else item.end
        if moment and now - timedelta(hours=1) <= moment <= horizon:
            nearby.append((moment, item))
    nearby.sort(key=lambda pair: pair[0])

    lines.append(f"UPCOMING (NEXT {settings.deadline_window_days} DAYS)")
    if nearby:
        for moment, item in nearby:
            lines.append(f"- {item.kind.upper()}: {item.label} - {_item_due(item, now, tz)}")
    else:
        lines.append("- Nothing due.")
    lines.append("")

    lines.append("ABSENCES")
    active = sorted(
        (entry for entry in absences.values() if entry.absent or entry.ratios),
        key=lambda entry: (-entry.absent, entry.code),
    )
    if active:
        for entry in active:
            ratio = f" - {entry.ratio_text()}" if entry.ratios else ""
            latest = f" - latest {format_local(entry.latest, tz, '%d %b')}" if entry.latest else ""
            lines.append(f"- {entry.code}: {entry.absent} absent of {entry.known} recorded{ratio}{latest}")
    else:
        lines.append("- No absences recorded.")
    lines.append(f"- Official absence warnings: {warnings}")
    lines.append("")

    if inbox_changes:
        lines.append("NOTIFICATIONS AND MESSAGES")
        for change in inbox_changes:
            lines.extend(_render_change(change))
        lines.append("")

    if calendar_result is not None:
        lines.append("GOOGLE CALENDAR")
        if calendar_result.get("error"):
            lines.append(f"- Sync failed: {calendar_result['error']}")
        else:
            lines.append(
                "- Synced: "
                f"{calendar_result.get('created', 0)} created, "
                f"{calendar_result.get('updated', 0)} updated, "
                f"{calendar_result.get('unchanged', 0)} unchanged."
            )
        lines.append("")

    if reminder_result is not None:
        lines.append("REMINDERS (GOOGLE CALENDAR)")
        if reminder_result.get("error"):
            lines.append(f"- Sync failed: {reminder_result['error']}")
        else:
            lines.append(
                "- Scheduled: "
                f"{reminder_result.get('upcoming', 0)} upcoming; "
                f"{reminder_result.get('created', 0)} created, "
                f"{reminder_result.get('updated', 0)} updated, "
                f"{reminder_result.get('deleted', 0)} removed, "
                f"{reminder_result.get('unchanged', 0)} unchanged."
            )
        lines.append("")

    error_list = list(errors)
    if error_list:
        lines.append("WARNINGS")
        for error in error_list:
            lines.append(f"- {error}")
        lines.append("")

    lines.append("--")
    lines.append("Generated automatically by DULMS Monitor.")
    return "\n".join(lines).strip() + "\n"


def build_alert_text(alerts: List[Alert], now: datetime, tz: ZoneInfo) -> str:
    """Compact message for an intraday escalation."""
    lines = [f"DULMS ALERT - {format_local(now, tz, '%a, %d %b %Y %I:%M %p')} (Cairo)"]
    for alert in alerts:
        priority = alert.priority.upper()
        lines.append(f"- [{priority}] {alert.title}")
        if alert.body:
            lines.append(f"  {alert.body}")
    lines.append("")
    lines.append("Alerts stop automatically when DULMS records the submission.")
    return "\n".join(lines).strip() + "\n"
