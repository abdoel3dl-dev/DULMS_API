"""Adaptive alert scheduling.

The policy escalates as a deadline approaches, stays quiet at night and stops
once the portal reports a submission. Alert state is persisted so repeated runs
never duplicate a notification.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import Any, Dict, Iterable, List, Optional, Tuple
from zoneinfo import ZoneInfo

from .config import Settings
from .dates import from_iso, human_delta, iso
from .models import AcademicItem

LOGGER = logging.getLogger(__name__)

MINUTE = 60
HOUR = 3600
DAY = 86400

# (seconds remaining threshold, repeat interval, stage, priority)
_ASSIGNMENT_POLICY: List[Tuple[int, int, str, str]] = [
    (2 * HOUR, 30 * MINUTE, "final-2h", "critical"),
    (6 * HOUR, HOUR, "final-6h", "high"),
    (12 * HOUR, 2 * HOUR, "final-12h", "high"),
    (24 * HOUR, 3 * HOUR, "final-24h", "normal"),
    (48 * HOUR, 6 * HOUR, "danger-48h", "normal"),
]

_EXAM_POLICY: List[Tuple[int, int, str, str]] = [
    (1 * HOUR, 30 * MINUTE, "exam-final", "critical"),
    (6 * HOUR, 2 * HOUR, "exam-6h", "high"),
    (24 * HOUR, 6 * HOUR, "exam-24h", "normal"),
]

_DIGEST_TOLERANCE = 60 * MINUTE
# Only ping about a missed deadline if it happened recently; older work is
# covered by the digest's pending section instead of a burst of stale alerts.
_MISSED_WINDOW = 24 * HOUR


@dataclass
class Alert:
    title: str
    body: str
    priority: str = "normal"
    stage: str = ""
    item_key: str = ""


@dataclass
class AlertResult:
    alerts: List[Alert] = field(default_factory=list)
    digest_due: bool = False
    digest_slot: Optional[str] = None
    next_check_at: Optional[datetime] = None
    states: Dict[str, Dict[str, Any]] = field(default_factory=dict)


def _parse_hhmm(value: str) -> time:
    hour, minute = value.strip().split(":")
    return time(int(hour), int(minute))


def _at_time(day: datetime, value: time, tz: ZoneInfo) -> datetime:
    return datetime.combine(day.date(), value).replace(tzinfo=tz)


def in_quiet_hours(moment: datetime, settings: Settings) -> bool:
    start = _parse_hhmm(settings.quiet_start)
    end = _parse_hhmm(settings.quiet_end)
    current = moment.timetz().replace(tzinfo=None)
    if start <= end:
        return start <= current < end
    return current >= start or current < end


def quiet_end(moment: datetime, settings: Settings) -> datetime:
    if not in_quiet_hours(moment, settings):
        return moment
    end = _parse_hhmm(settings.quiet_end)
    candidate = _at_time(moment, end, settings.timezone)
    if candidate <= moment:
        candidate += timedelta(days=1)
    return candidate


def _digest_slots(now: datetime, settings: Settings) -> List[datetime]:
    slots = []
    for raw in settings.digest_times.split(","):
        if raw.strip():
            slots.append(_at_time(now, _parse_hhmm(raw), settings.timezone))
    return sorted(slots)


def current_digest_slot(now: datetime, settings: Settings) -> Optional[datetime]:
    for slot in reversed(_digest_slots(now, settings)):
        if slot <= now < slot + timedelta(seconds=_DIGEST_TOLERANCE):
            return slot
    return None


def next_digest_slot(now: datetime, settings: Settings) -> datetime:
    candidates = [slot for slot in _digest_slots(now, settings) if slot > now]
    if candidates:
        return candidates[0]
    return _digest_slots(now, settings)[0] + timedelta(days=1)


def _assignment_step(seconds_left: float) -> Optional[Tuple[int, str, str]]:
    for threshold, interval, stage, priority in _ASSIGNMENT_POLICY:
        if seconds_left <= threshold:
            return interval, stage, priority
    return None


def _exam_step(seconds_left: float) -> Optional[Tuple[int, str, str]]:
    for threshold, interval, stage, priority in _EXAM_POLICY:
        if seconds_left <= threshold:
            return interval, stage, priority
    return None


def _state_item(states: Dict[str, Dict[str, Any]], key: str) -> Dict[str, Any]:
    return states.setdefault(
        key,
        {
            "next_alert_at": None,
            "last_alert_at": None,
            "stage": None,
            "missed_sent": False,
            "live_sent": False,
            "day_sent": False,
            "started_sent": False,
            "completed_at": None,
            "updated_at": None,
        },
    )


def _due(state: Dict[str, Any], now: datetime, tz: ZoneInfo) -> bool:
    next_at = from_iso(state.get("next_alert_at"), tz)
    return next_at is None or now >= next_at


def _set_next(state: Dict[str, Any], moment: Optional[datetime]) -> None:
    state["next_alert_at"] = iso(moment)


def _emit(
    *,
    result: AlertResult,
    state: Dict[str, Any],
    now: datetime,
    settings: Settings,
    title: str,
    body: str,
    priority: str,
    stage: str,
    item_key: str,
    next_at: Optional[datetime],
) -> bool:
    if in_quiet_hours(now, settings) and priority != "critical":
        state["next_alert_at"] = iso(quiet_end(now, settings))
        return False
    state["last_alert_at"] = iso(now)
    state["stage"] = stage
    state["next_alert_at"] = iso(next_at)
    state["updated_at"] = iso(now)
    result.alerts.append(
        Alert(
            title=title,
            body=body,
            priority=priority,
            stage=stage,
            item_key=item_key,
        )
    )
    return True


def _fmt_due(item: AcademicItem, tz: ZoneInfo) -> str:
    if item.end:
        return item.end.astimezone(tz).strftime("%a %d %b %I:%M %p")
    return "time not published"


def _assignment_alerts(
    item: AcademicItem,
    state: Dict[str, Any],
    result: AlertResult,
    now: datetime,
    settings: Settings,
) -> None:
    tz = settings.timezone
    if item.end is None:
        return
    if now >= item.end:
        if not state.get("missed_sent"):
            if (now - item.end).total_seconds() > _MISSED_WINDOW:
                state["missed_sent"] = True
                _set_next(state, None)
                return
            body = f"Deadline passed {human_delta(item.end, now)}. The portal still shows it as not submitted."
            sent = _emit(
                result=result,
                state=state,
                now=now,
                settings=settings,
                title=f"MISSED: {item.label}",
                body=body,
                priority="high",
                stage="missed",
                item_key=item.key,
                next_at=None,
            )
            state["missed_sent"] = sent or not in_quiet_hours(now, settings)
        return

    seconds_left = (item.end - now).total_seconds()
    step = _assignment_step(seconds_left)
    if step is None:
        _set_next(state, None)
        return
    interval, stage, priority = step
    if not _due(state, now, tz):
        return
    minutes = max(1, int(seconds_left // 60))
    body = (
        f"Due {_fmt_due(item, tz)} ({human_delta(item.end, now)}). "
        f"Status: {item.status_label}."
    )
    next_at = min(now + timedelta(seconds=interval), item.end + timedelta(minutes=1))
    _emit(
        result=result,
        state=state,
        now=now,
        settings=settings,
        title=f"{item.label} in {minutes} min" if minutes < 120 else f"{item.label} due soon",
        body=body,
        priority=priority,
        stage=stage,
        item_key=item.key,
        next_at=next_at,
    )


def _quiz_alerts(
    item: AcademicItem,
    state: Dict[str, Any],
    result: AlertResult,
    now: datetime,
    settings: Settings,
) -> None:
    tz = settings.timezone
    start, end = item.start, item.end
    if start is None:
        return
    if now >= (end or start):
        if not state.get("missed_sent"):
            if (now - (end or start)).total_seconds() > _MISSED_WINDOW:
                state["missed_sent"] = True
                _set_next(state, None)
                return
            body = "The quiz window closed and DULMS shows no attempt. Check the portal immediately."
            sent = _emit(
                result=result,
                state=state,
                now=now,
                settings=settings,
                title=f"MISSED QUIZ: {item.label}",
                body=body,
                priority="high",
                stage="missed",
                item_key=item.key,
                next_at=None,
            )
            state["missed_sent"] = sent or not in_quiet_hours(now, settings)
        return

    if start <= now < (end or start):
        if not state.get("live_sent"):
            minutes_left = max(1, int(((end or start) - now).total_seconds() // 60))
            _emit(
                result=result,
                state=state,
                now=now,
                settings=settings,
                title=f"QUIZ LIVE NOW: {item.label}",
                body=f"Window closes {_fmt_due(item, tz)} (in {minutes_left} min). Take it now.",
                priority="critical",
                stage="live",
                item_key=item.key,
                next_at=(end or start) + timedelta(minutes=1),
            )
            state["live_sent"] = True
        else:
            _set_next(state, (end or start) + timedelta(minutes=1))
        return

    if start.date() != now.date():
        _set_next(state, None)
        return

    seconds_to_start = (start - now).total_seconds()
    interval = 2 * HOUR if seconds_to_start > HOUR else 30 * MINUTE
    priority = "critical" if seconds_to_start <= HOUR else "high"
    stage = "quiz-final-hour" if seconds_to_start <= HOUR else "quiz-day"
    if not _due(state, now, tz):
        return
    minutes = max(1, int(seconds_to_start // 60))
    title = f"QUIZ in {minutes} min: {item.label}" if minutes < 120 else f"Quiz today: {item.label}"
    body = (
        f"Starts {start.astimezone(tz).strftime('%I:%M %p')} and closes "
        f"{_fmt_due(item, tz)}. Status: {item.status_label}."
    )
    _emit(
        result=result,
        state=state,
        now=now,
        settings=settings,
        title=title,
        body=body,
        priority=priority,
        stage=stage,
        item_key=item.key,
        next_at=min(now + timedelta(seconds=interval), start + timedelta(minutes=1)),
    )


def _exam_alerts(
    item: AcademicItem,
    state: Dict[str, Any],
    result: AlertResult,
    now: datetime,
    settings: Settings,
) -> None:
    tz = settings.timezone
    start = item.start
    if start is None:
        return
    if now >= start:
        if not state.get("started_sent"):
            if (now - start).total_seconds() > _MISSED_WINDOW:
                state["started_sent"] = True
                _set_next(state, None)
                return
            _emit(
                result=result,
                state=state,
                now=now,
                settings=settings,
                title=f"EXAM STARTED: {item.label}",
                body=f"Started {_fmt_due(item, tz)}. Check your exam hall.",
                priority="high",
                stage="exam-started",
                item_key=item.key,
                next_at=None,
            )
            state["started_sent"] = True
        return
    seconds_left = (start - now).total_seconds()
    step = _exam_step(seconds_left)
    if step is None:
        _set_next(state, None)
        return
    interval, stage, priority = step
    if not _due(state, now, tz):
        return
    minutes = max(1, int(seconds_left // 60))
    _emit(
        result=result,
        state=state,
        now=now,
        settings=settings,
        title=f"EXAM in {minutes} min: {item.label}" if minutes < 120 else f"Exam soon: {item.label}",
        body=f"Starts {start.astimezone(tz).strftime('%a %d %b %I:%M %p')}"
        + (f" in {item.details.get('room')}" if item.details.get("room") else ""),
        priority=priority,
        stage=stage,
        item_key=item.key,
        next_at=min(now + timedelta(seconds=interval), start + timedelta(minutes=1)),
    )


def evaluate_alerts(
    items: Iterable[AcademicItem],
    previous_states: Dict[str, Dict[str, Any]],
    now: datetime,
    settings: Settings,
    digest_last_slot: Optional[str],
) -> AlertResult:
    result = AlertResult()
    states = {
        key: {
            "next_alert_at": None,
            "last_alert_at": None,
            "stage": None,
            "missed_sent": False,
            "live_sent": False,
            "day_sent": False,
            "started_sent": False,
            "completed_at": None,
            "updated_at": None,
            **(previous_states.get(key) or {}),
        }
        for key in previous_states
    }

    for item in items:
        state = _state_item(states, item.key)
        if item.submitted and item.kind in {"assignment", "quiz"}:
            if not state.get("completed_at"):
                state["completed_at"] = iso(now)
                state["updated_at"] = iso(now)
                _set_next(state, None)
            continue
        if not settings.alerts_enabled:
            continue
        if item.kind == "assignment":
            _assignment_alerts(item, state, result, now, settings)
        elif item.kind == "quiz":
            _quiz_alerts(item, state, result, now, settings)
        elif item.kind == "exam":
            _exam_alerts(item, state, result, now, settings)

    slot = current_digest_slot(now, settings)
    if slot is not None and slot.isoformat() != digest_last_slot:
        result.digest_due = True
        result.digest_slot = slot.isoformat()

    candidates: List[datetime] = []
    if settings.refresh_interval_minutes > 0:
        candidates.append(now + timedelta(minutes=settings.refresh_interval_minutes))
    candidates.append(next_digest_slot(now, settings))
    critical_pending = False
    for state in states.values():
        next_at = from_iso(state.get("next_alert_at"), settings.timezone)
        if next_at:
            candidates.append(next_at)
            if state.get("stage") in {"final-2h", "quiz-final-hour", "live", "exam-final"}:
                critical_pending = True
    next_check = min(candidates)
    if next_check < now + timedelta(minutes=5):
        next_check = now + timedelta(minutes=5)
    if in_quiet_hours(next_check, settings) and not critical_pending:
        next_check = quiet_end(next_check, settings)

    result.next_check_at = next_check
    result.states = states
    result.alerts.sort(key=lambda alert: {"critical": 0, "high": 1, "normal": 2}.get(alert.priority, 3))
    return result
