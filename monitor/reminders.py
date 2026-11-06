"""Calendar-mapped reminder schedule.

Every notification the monitor would send is also represented as a short
Google Calendar event with a popup at its start.  The schedule is dynamic:

* twice-daily digests at 07:00 and 19:00 list all pending work
* assignments escalate every 6h/3h/2h/1h/30m as the deadline approaches
* quizzes and exams get 3-hourly reminders on the day and 30-minute reminders
  during the final hour
* quiet hours (23:00-06:30) suppress non-critical reminders
* submitted work produces no future reminders
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Dict, Iterable, List, Optional
from zoneinfo import ZoneInfo

from .alerts import in_quiet_hours
from .config import Settings
from .dates import format_local, human_delta
from .models import AcademicItem

REMINDER_VERSION = "1"
SLOT_DURATION = timedelta(minutes=10)
_QUIZ_DAY_HOURS = (7, 10, 13, 16, 19, 22)
_ASSIGNMENT_STAGES = (
    (timedelta(hours=48), timedelta(hours=24), timedelta(hours=6)),
    (timedelta(hours=24), timedelta(hours=12), timedelta(hours=3)),
    (timedelta(hours=12), timedelta(hours=6), timedelta(hours=2)),
    (timedelta(hours=6), timedelta(hours=2), timedelta(hours=1)),
    (timedelta(hours=2), timedelta(0), timedelta(minutes=30)),
)


@dataclass(frozen=True)
class ReminderSlot:
    key: str
    start: datetime
    end: datetime
    summary: str
    description: str
    kind: str

    def fingerprint(self) -> str:
        payload = "|".join(
            [
                self.key,
                self.summary,
                self.description,
                self.start.isoformat(),
                self.end.isoformat(),
                REMINDER_VERSION,
            ]
        )
        return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def _at(day: date, hour: int, minute: int, tz: ZoneInfo) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=tz)


def _stage_moments(
    target: datetime,
    before: timedelta,
    after: timedelta,
    step: timedelta,
    now: datetime,
) -> List[datetime]:
    """Reminder times inside a stage, anchored backwards from the deadline.

    Anchoring to the deadline (instead of wall-clock midnight) keeps the
    schedule deterministic between runs and guarantees an even cadence all the
    way to the deadline, including through quiet hours.
    """
    earliest = target - before
    moment = target - after
    moments: List[datetime] = []
    while moment >= earliest:
        if moment > now + timedelta(minutes=1):
            moments.append(moment)
        moment -= step
    moments.reverse()
    return moments


def _digest_hours(settings: Settings) -> List[tuple[int, int]]:
    hours: List[tuple[int, int]] = []
    for raw in settings.digest_times.split(","):
        raw = raw.strip()
        if not raw:
            continue
        hour, minute = raw.split(":", 1)
        hours.append((int(hour), int(minute)))
    return hours


def _is_digest_time(moment: datetime, settings: Settings) -> bool:
    return any(moment.hour == hour and moment.minute == minute for hour, minute in _digest_hours(settings))


def _target(item: AcademicItem) -> Optional[datetime]:
    if item.kind == "assignment":
        return item.end
    return item.start


def _active(item: AcademicItem, now: datetime) -> bool:
    target = _target(item)
    if target is None or target <= now:
        return False
    return not item.submitted


def _pending(items: Iterable[AcademicItem], now: datetime, settings: Settings) -> List[AcademicItem]:
    horizon = now + timedelta(days=settings.pending_horizon_days)
    floor = now - timedelta(days=3)
    pending = []
    for item in items:
        if item.kind in {"assignment", "quiz"}:
            if item.submitted or item.end is None:
                continue
            if floor <= item.end <= horizon:
                pending.append(item)
        elif item.kind == "exam":
            if item.start is not None and now <= item.start <= horizon:
                pending.append(item)
    pending.sort(key=lambda item: _target(item) or now)
    return pending


def _pending_line(item: AcademicItem, now: datetime, tz: ZoneInfo) -> str:
    target = _target(item)
    if target is None:
        return f"- {item.kind.upper()}: {item.label}"
    marker = ""
    if item.kind in {"assignment", "quiz"} and target < now:
        marker = "[OVERDUE] "
    when = "due" if item.kind == "assignment" else "starts"
    return f"- {marker}{item.kind.upper()}: {item.label} - {when} {format_local(target, tz)}"


def _digest_slots(
    items: List[AcademicItem], settings: Settings, now: datetime, horizon_end: datetime
) -> List[ReminderSlot]:
    pending = _pending(items, now, settings)
    if not pending:
        return []
    tz = settings.timezone
    lines = [f"DULMS pending work ({len(pending)}):"]
    lines.extend(_pending_line(item, now, tz) for item in pending)
    lines.append("")
    lines.append("Source: DULMS Monitor")
    description = "\n".join(lines)
    summary = f"DULMS: {len(pending)} pending task" + ("" if len(pending) == 1 else "s")

    slots: List[ReminderSlot] = []
    day = now.date()
    while day <= horizon_end.date():
        for hour, minute in _digest_hours(settings):
            moment = _at(day, hour, minute, tz)
            if moment <= now + timedelta(minutes=1) or moment > horizon_end:
                continue
            key = f"digest|{moment.isoformat()}"
            slots.append(
                ReminderSlot(
                    key=key,
                    start=moment,
                    end=moment + SLOT_DURATION,
                    summary=summary,
                    description=description,
                    kind="digest",
                )
            )
        day += timedelta(days=1)
    return slots


def _assignment_slots(item: AcademicItem, settings: Settings, now: datetime) -> List[ReminderSlot]:
    target = item.end
    if target is None or target - now > timedelta(hours=48):
        return []
    tz = settings.timezone
    slots: List[ReminderSlot] = []

    def add(moment: datetime, *, critical: bool) -> None:
        if moment <= now + timedelta(minutes=1) or moment > target:
            return
        if _is_digest_time(moment, settings):
            return
        if in_quiet_hours(moment, settings) and not critical:
            return
        remaining = target - moment
        end = min(moment + SLOT_DURATION, target)
        if end <= moment:
            end = moment + timedelta(minutes=1)
        key = f"{item.key}|{moment.isoformat()}"
        slots.append(
            ReminderSlot(
                key=key,
                start=moment,
                end=end,
                summary=f"Reminder: {item.label} due {human_delta(target, moment)}",
                description=(
                    f"DULMS assignment reminder\n"
                    f"Course: {item.course_code} {item.course_name}".strip()
                    + f"\nTitle: {item.title}\nDeadline: {format_local(target, tz)}\n"
                    f"Remaining at this reminder: {human_delta(target, moment).removeprefix('in ')}\n"
                    f"Status: {item.status_label}"
                    + (f"\n{item.url}" if item.url else "")
                    + "\nSource: DULMS Monitor"
                ),
                kind=item.kind,
            )
        )

    for before, after, step in _ASSIGNMENT_STAGES:
        critical = before <= timedelta(hours=2)
        for moment in _stage_moments(target, before, after, step, now):
            add(moment, critical=critical)

    # A final event exactly at the deadline; the main calendar block starts 30
    # minutes earlier, so this is the "deadline now" popup.
    if target > now + timedelta(minutes=1):
        key = f"{item.key}|{target.isoformat()}"
        slots.append(
            ReminderSlot(
                key=key,
                start=target,
                end=target + SLOT_DURATION,
                summary=f"DEADLINE NOW: {item.label}",
                description=(
                    f"DULMS assignment deadline\n"
                    f"Course: {item.course_code} {item.course_name}".strip()
                    + f"\nTitle: {item.title}\nDeadline: {format_local(target, tz)}\n"
                    f"Status: {item.status_label}"
                    + (f"\n{item.url}" if item.url else "")
                    + "\nSource: DULMS Monitor"
                ),
                kind=item.kind,
            )
        )
    return slots


def _event_slots(item: AcademicItem, settings: Settings, now: datetime) -> List[ReminderSlot]:
    target = _target(item)
    if target is None or target <= now:
        return []
    tz = settings.timezone
    slots: List[ReminderSlot] = []

    def add(moment: datetime, *, critical: bool) -> None:
        if moment <= now + timedelta(minutes=1) or moment >= target:
            return
        if _is_digest_time(moment, settings):
            return
        if in_quiet_hours(moment, settings) and not critical:
            return
        remaining = target - moment
        key = f"{item.key}|{moment.isoformat()}"
        slots.append(
            ReminderSlot(
                key=key,
                start=moment,
                end=min(moment + SLOT_DURATION, target),
                summary=f"Reminder: {item.label} starts {human_delta(target, moment)}",
                description=(
                    f"DULMS {item.kind} reminder\n"
                    f"Course: {item.course_code} {item.course_name}".strip()
                    + f"\nTitle: {item.title}\nStarts: {format_local(target, tz)}\n"
                    f"Remaining at this reminder: {human_delta(target, moment).removeprefix('in ')}\n"
                    f"Status: {item.status_label}"
                    + (f"\n{item.url}" if item.url else "")
                    + "\nSource: DULMS Monitor"
                ),
                kind=item.kind,
            )
        )

    time_to_start = target - now
    if time_to_start <= timedelta(hours=24):
        for hour in _QUIZ_DAY_HOURS:
            moment = _at(target.date(), hour, 0, tz)
            if moment < target - timedelta(hours=1):
                add(moment, critical=False)
    # Hourly during the final six hours, then every 30 minutes in the final
    # hour.  The final-hour pass is critical so it survives quiet hours.
    if time_to_start <= timedelta(hours=6):
        for hours in range(6, 0, -1):
            add(target - timedelta(hours=hours), critical=False)
    if time_to_start <= timedelta(hours=6):
        for minutes in (60, 30):
            add(target - timedelta(minutes=minutes), critical=True)
    return slots


def build_reminders(items: List[AcademicItem], settings: Settings, now: datetime) -> List[ReminderSlot]:
    """Return every reminder event that should exist in the calendar now."""
    if not settings.reminders_enabled:
        return []
    horizon_end = now + timedelta(days=settings.reminder_horizon_days)
    slots: Dict[str, ReminderSlot] = {}
    for slot in _digest_slots(items, settings, now, horizon_end):
        slots[slot.key] = slot
    for item in items:
        if not _active(item, now):
            continue
        if item.kind == "assignment":
            for slot in _assignment_slots(item, settings, now):
                if slot.start <= horizon_end:
                    slots[slot.key] = slot
        elif item.kind in {"quiz", "exam"}:
            for slot in _event_slots(item, settings, now):
                if slot.start <= horizon_end:
                    slots[slot.key] = slot
    return sorted(slots.values(), key=lambda slot: slot.start)
