"""Google Calendar synchronisation for academic deadlines and exams."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .config import Settings
from .models import AcademicItem

LOGGER = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
_PREFIX = {"assignment": "Due", "quiz": "Quiz", "exam": "Exam"}
# Bump when event layout changes so existing events are patched, not skipped.
EVENT_VERSION = "3"

_REMINDERS = {
    "assignment": [1440, 360, 120, 60, 30],
    "quiz": [120, 60, 30, 10, 0],
    "exam": [10080, 4320, 1440, 60, 0],
}


def calendar_service(settings: Settings, scopes: Optional[List[str]] = None):
    credentials = Credentials(
        token=None,
        refresh_token=settings.google_refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        scopes=scopes or SCOPES,
    )
    credentials.refresh(Request())
    return build("calendar", "v3", credentials=credentials, cache_discovery=False)


def _event_times(item: AcademicItem) -> Optional[tuple[datetime, datetime]]:
    if item.kind == "assignment" and item.end:
        start, end = item.end - timedelta(minutes=30), item.end
    elif item.start and item.end:
        start, end = item.start, item.end
    elif item.end:
        start, end = item.end - timedelta(minutes=30), item.end
    elif item.start:
        start, end = item.start, item.start + timedelta(minutes=30)
    else:
        return None
    if end <= start:
        end = start + timedelta(minutes=30)
    return start, end


def _status(item: AcademicItem, now: datetime) -> str:
    if item.kind in {"assignment", "quiz"} and item.submitted:
        return "submitted"
    moment = item.end or item.start
    if item.kind in {"assignment", "quiz"} and moment and moment < now:
        return "missed"
    return "active"


def _event_body(
    item: AcademicItem, settings: Settings, times: tuple[datetime, datetime], now: datetime
) -> Dict[str, Any]:
    start, end = times
    status = _status(item, now)
    prefix = _PREFIX.get(item.kind, "DULMS")
    if status == "submitted":
        summary = f"Done: {item.label}"
    elif status == "missed":
        summary = f"MISSED: {item.label}"
    else:
        summary = f"{prefix}: {item.label}"
    description_lines = [
        f"DULMS {item.kind}",
        f"Course: {item.course_code} {item.course_name}".strip(),
        f"Title: {item.title}",
        f"Status: {item.status_label}",
    ]
    if item.grade is not None:
        description_lines.append(f"Grade: {item.grade:g} / {item.max_grade:g}" if item.max_grade else f"Grade: {item.grade:g}")
    if item.url:
        description_lines.append(item.url)
    description_lines.append("Source: DULMS Monitor")

    overrides = [] if status != "active" else [
        {"method": "popup", "minutes": minutes} for minutes in _REMINDERS.get(item.kind, [60])
    ]

    body: Dict[str, Any] = {
        "summary": summary,
        "description": "\n".join(description_lines),
        "start": {"dateTime": start.isoformat(), "timeZone": settings.timezone_name},
        "end": {"dateTime": end.isoformat(), "timeZone": settings.timezone_name},
        "reminders": {"useDefault": False, "overrides": overrides},
        "extendedProperties": {"private": {"dulmsKey": item.key}},
    }
    if status == "submitted":
        body["colorId"] = "2"
    elif status == "missed":
        body["colorId"] = "11"
    if item.kind == "exam" and item.details.get("room"):
        body["location"] = str(item.details["room"])
    return body


def sync_calendar(
    items: List[AcademicItem],
    settings: Settings,
    calendar_state: Dict[str, Dict[str, str]],
    now: datetime,
) -> Dict[str, Any]:
    result: Dict[str, Any] = {"created": 0, "updated": 0, "unchanged": 0, "error": None}
    if not settings.calendar_enabled:
        result["error"] = "calendar sync disabled"
        return result
    try:
        service = calendar_service(settings)
    except Exception as exc:  # pragma: no cover - network/auth failure
        LOGGER.exception("Google Calendar authentication failed")
        result["error"] = f"authentication failed: {exc}"
        return result

    horizon_start = now - timedelta(days=settings.calendar_lookback_days)
    horizon_end = now + timedelta(days=settings.calendar_lookahead_days)

    for item in items:
        times = _event_times(item)
        if times is None:
            continue
        moment = times[1] if item.kind == "assignment" else times[0]
        if not (horizon_start <= moment <= horizon_end):
            continue
        status = _status(item, now)
        fingerprint = f"{item.fingerprint()}:{status}:v{EVENT_VERSION}"
        previous = calendar_state.get(item.key) or {}
        body = _event_body(item, settings, times, now)

        if previous.get("event_id") and previous.get("fingerprint") == fingerprint:
            result["unchanged"] += 1
            continue

        try:
            if previous.get("event_id"):
                try:
                    service.events().patch(
                        calendarId=settings.google_calendar_id,
                        eventId=previous["event_id"],
                        body=body,
                    ).execute()
                    result["updated"] += 1
                    calendar_state[item.key] = {"event_id": previous["event_id"], "fingerprint": fingerprint}
                    continue
                except HttpError as exc:
                    if exc.resp.status not in (404, 410):
                        raise
                    LOGGER.info("Calendar event %s vanished; recreating", previous["event_id"])
            created = (
                service.events()
                .insert(calendarId=settings.google_calendar_id, body=body)
                .execute()
            )
            calendar_state[item.key] = {"event_id": created["id"], "fingerprint": fingerprint}
            result["created"] += 1
        except HttpError as exc:  # pragma: no cover - API failure
            LOGGER.error("Calendar sync failed for %s: %s", item.key, exc)
            result["error"] = str(exc)
        except Exception as exc:  # pragma: no cover - defensive
            LOGGER.exception("Unexpected calendar error for %s", item.key)
            result["error"] = str(exc)

    return result

