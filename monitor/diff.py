"""Change detection between consecutive monitor runs."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Optional
from zoneinfo import ZoneInfo

from .dates import format_local, human_delta
from .models import AbsenceInfo, AcademicItem, Change, PortalMessage, PortalNotification

_KIND_NAMES = {"assignment": "assignment", "quiz": "quiz", "exam": "exam"}


def _start_of_day(moment: datetime) -> datetime:
    return moment.replace(hour=0, minute=0, second=0, microsecond=0)


def _describe_item(item: AcademicItem, tz: ZoneInfo) -> str:
    parts = []
    if item.start:
        parts.append(f"opens {format_local(item.start, tz)}")
    if item.end:
        parts.append(f"due {format_local(item.end, tz)}")
    if not parts:
        parts.append("no published time")
    if item.grade is not None and item.max_grade:
        parts.append(f"grade {item.grade:g}/{item.max_grade:g}")
    return " | ".join(parts)


def compute_changes(
    *,
    items: List[AcademicItem],
    previous_items: Dict[str, dict],
    absences: Dict[str, AbsenceInfo],
    previous_absences: Dict[str, dict],
    notifications: List[PortalNotification],
    seen_notifications: Iterable[str],
    messages: List[PortalMessage],
    seen_messages: Iterable[str],
    grades: Optional[List[dict]] = None,
    previous_grades: Optional[Dict[str, dict]] = None,
    warnings_now: int,
    warnings_before: int,
    now: datetime,
    tz: ZoneInfo,
    window_days: int,
    baseline: bool,
) -> List[Change]:
    changes: List[Change] = []
    grades = grades or []
    previous_grades = previous_grades or {}
    seen_notifications = set(seen_notifications)
    seen_messages = set(seen_messages)
    window_end = now + timedelta(days=window_days)
    today = _start_of_day(now)

    for item in items:
        kind_name = _KIND_NAMES.get(item.kind, item.kind)

        if not baseline:
            previous = previous_items.get(item.key)
            if previous is None:
                changes.append(
                    Change(
                        kind="new_item",
                        title=f"New {kind_name}: {item.label}",
                        body=_describe_item(item, tz),
                        item_key=item.key,
                    )
                )
            else:
                previous_grade = previous.get("grade")
                previous_fingerprint = previous.get("fingerprint")
                if item.grade is not None and previous_grade is None:
                    changes.append(
                        Change(
                            kind="grade",
                            title=f"Grade posted: {item.label}",
                            body=f"{item.grade:g}/{item.max_grade:g}" if item.max_grade else f"{item.grade:g}",
                            item_key=item.key,
                        )
                    )
                elif previous_fingerprint and previous_fingerprint != item.fingerprint():
                    previous_end = previous.get("end")
                    reason = "details updated"
                    if previous_end and item.end and previous_end != item.end.isoformat():
                        reason = f"deadline changed to {format_local(item.end, tz)}"
                    changes.append(
                        Change(
                            kind="updated_item",
                            title=f"Updated {kind_name}: {item.label}",
                            body=reason,
                            item_key=item.key,
                        )
                    )

        if item.end and now - timedelta(hours=1) <= item.end <= window_end:
            is_today = _start_of_day(item.end) == today
            due_soon = human_delta(item.end, now)
            if item.kind == "quiz":
                prefix = "Quiz today" if is_today else "Quiz soon"
            elif item.kind == "exam":
                prefix = "Exam today" if is_today else "Exam soon"
            else:
                prefix = "Due today" if is_today else "Deadline soon"
            changes.append(
                Change(
                    kind="deadline_today" if is_today else "deadline",
                    title=f"{prefix}: {item.label}",
                    body=f"{format_local(item.end, tz)} ({due_soon})",
                    severity="critical" if is_today else "warning",
                    item_key=f"deadline:{item.key}",
                )
            )

    if not baseline:
        for grade in grades:
            key = str(grade.get("key") or "")
            if key and key not in previous_grades:
                values = " | ".join(str(value) for value in grade.get("values") or [])
                changes.append(
                    Change(
                        kind="grade",
                        title="New or updated grade posted",
                        body=values or "Grades Book changed",
                        severity="high",
                    )
                )

        for code, absence in absences.items():
            previous = previous_absences.get(code)
            if not previous:
                continue
            previous_absent = int(previous.get("absent", 0))
            if absence.absent > previous_absent:
                added = absence.absent - previous_absent
                ratio = f" ({absence.ratio_text()})" if absence.ratios else ""
                latest = format_local(absence.latest, tz, "%d %b") if absence.latest else "unknown date"
                changes.append(
                    Change(
                        kind="absence",
                        title=f"Absence recorded: {code} +{added}",
                        body=f"total {absence.absent} absent{ratio}; latest {latest}",
                        severity="warning",
                    )
                )

        if warnings_now > warnings_before:
            changes.append(
                Change(
                    kind="warning",
                    title="Absence warning count increased",
                    body=f"{warnings_before} -> {warnings_now}",
                    severity="critical",
                )
            )

        for notification in notifications:
            if notification.notification_id in seen_notifications:
                continue
            sender = notification.sender or "DULMS"
            when = format_local(notification.date, tz, "%d %b %H:%M")
            changes.append(
                Change(
                    kind="notification",
                    title=notification.text or "New notification",
                    body=f"{sender} | {when}",
                )
            )

        for message in messages:
            if message.message_id in seen_messages:
                continue
            body = message.body.replace("\n", " ").strip()
            if len(body) > 240:
                body = body[:237] + "..."
            when = format_local(message.date, tz, "%d %b %H:%M")
            changes.append(
                Change(
                    kind="message",
                    title=f"New message from {message.sender or 'DULMS'}",
                    body=f"{when}: {body}",
                )
            )

    changes.sort(key=lambda change: (change.sort_key, change.title))
    return changes
