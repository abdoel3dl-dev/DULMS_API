"""Entry point for the adaptive DULMS monitor."""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from .alerts import AlertResult, current_digest_slot, evaluate_alerts
from .config import ConfigError, Settings
from .dates import from_iso
from .diff import compute_changes
from .gcal import sync_calendar, sync_reminders
from .models import AbsenceInfo, AcademicItem, PortalMessage, PortalNotification
from .notify import NotificationError, build_notifier
from .portal import Portal
from .reminders import build_reminders
from .report import build_alert_text, build_report
from .state import StateStore, default_state

LOGGER = logging.getLogger("dulms_monitor")


def _configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    logging.getLogger("googleapiclient.discovery").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)


def _parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Adaptive DULMS monitor")
    parser.add_argument("--dry-run", action="store_true", help="Print without sending or saving state")
    parser.add_argument("--init-state", action="store_true", help="Seed state without WhatsApp alerts")
    parser.add_argument("--console", action="store_true", help="Force printing messages to stdout")
    parser.add_argument("--force", action="store_true", help="Bypass the next-check gate")
    return parser.parse_args(argv)


def _collect(previous_items: Dict[str, Any], tz) -> List[AcademicItem]:
    return [AcademicItem.from_state(data, tz) for data in previous_items.values()]


def _skip_due(state: Dict[str, Any], now: datetime, settings: Settings) -> bool:
    if settings.force_run or settings.dry_run or settings.init_state:
        return False
    if not state.get("initialized"):
        return False
    next_at = from_iso(state.get("next_check_at"), settings.timezone)
    if next_at and now < next_at:
        LOGGER.info("Not due yet; next check at %s", next_at.isoformat())
        return True
    return False


def run(argv: Optional[List[str]] = None) -> int:
    args = _parse_args(argv)
    _configure_logging()

    try:
        settings = Settings.from_env()
        settings = replace(
            settings,
            dry_run=args.dry_run or settings.dry_run,
            init_state=args.init_state or settings.init_state,
            force_run=args.force or settings.force_run,
        )
        settings.validate()
    except ConfigError as exc:
        LOGGER.error("Configuration error: %s", exc)
        return 2

    tz = settings.timezone
    now = datetime.now(tz)
    store = StateStore(settings)
    state = store.load()
    baseline = not state.get("initialized", False) or settings.init_state

    if _skip_due(state, now, settings):
        return 0

    errors: List[str] = []
    portal = Portal(settings)
    try:
        portal.login()
    except Exception as exc:
        LOGGER.error("Cannot authenticate: %s", exc)
        return 2

    semester = portal.fetch_semester()

    profile: Dict[str, Any] = {}
    try:
        profile = portal.fetch_profile()
    except Exception as exc:
        LOGGER.warning("Profile fetch failed: %s", exc)
        errors.append(f"Profile fetch failed: {exc}")
        profile = dict(state.get("profile") or {})

    previous_items: Dict[str, Any] = dict(state.get("items") or {})
    items: List[AcademicItem] = []
    fetchers: List[tuple[str, Callable[[], List[AcademicItem]]]] = [
        ("assignments", portal.fetch_assignments),
        ("quizzes", portal.fetch_quizzes),
        ("exams", portal.fetch_exams),
    ]
    for kind, fetcher in fetchers:
        try:
            fetched = fetcher()
            items.extend(fetched)
            LOGGER.info("Fetched %s %s items", len(fetched), kind)
        except Exception as exc:
            LOGGER.warning("%s fetch failed: %s", kind, exc)
            errors.append(f"{kind.capitalize()} fetch failed: {exc}")
            items.extend(item for item in _collect(previous_items, tz) if item.kind == kind)

    absences: Dict[str, AbsenceInfo] = {}
    absences_ok = True
    try:
        absences = portal.fetch_absences()
        LOGGER.info("Fetched absence records for %s courses", len(absences))
    except Exception as exc:
        absences_ok = False
        LOGGER.warning("Attendance fetch failed: %s", exc)
        errors.append(f"Attendance fetch failed: {exc}")
        absences = {
            code: AbsenceInfo.from_state(code, data, tz)
            for code, data in (state.get("absences") or {}).items()
        }

    previous_grades: Dict[str, Any] = dict(state.get("grades") or {})
    grades: List[Dict[str, Any]] = []
    grades_ok = True
    try:
        grades = portal.fetch_grades()
        LOGGER.info("Fetched %s Grades Book rows", len(grades))
    except Exception as exc:
        grades_ok = False
        LOGGER.warning("Grades Book fetch failed: %s", exc)
        errors.append(f"Grades Book fetch failed: {exc}")
        grades = list(previous_grades.values())

    notifications: List[PortalNotification] = []
    notifications_ok = True
    try:
        notifications = portal.fetch_notifications()
    except Exception as exc:
        notifications_ok = False
        LOGGER.warning("Notifications fetch failed: %s", exc)
        errors.append(f"Notifications fetch failed: {exc}")

    messages: List[PortalMessage] = []
    messages_ok = True
    try:
        messages = portal.fetch_messages()
    except Exception as exc:
        messages_ok = False
        LOGGER.warning("Messages fetch failed: %s", exc)
        errors.append(f"Messages fetch failed: {exc}")

    warnings_before = int(state.get("warnings") or 0)
    warnings_now = int(profile.get("absence_warnings") or warnings_before)

    changes = compute_changes(
        items=items,
        previous_items=previous_items,
        absences=absences,
        previous_absences=state.get("absences") or {},
        notifications=notifications if notifications_ok else [],
        seen_notifications=state.get("notifications") or [],
        messages=messages if messages_ok else [],
        seen_messages=state.get("messages") or [],
        grades=grades,
        previous_grades=previous_grades,
        warnings_now=warnings_now,
        warnings_before=warnings_before,
        now=now,
        tz=tz,
        window_days=settings.deadline_window_days,
        baseline=baseline,
    )
    LOGGER.info("Detected %s changes", len(changes))

    alert_result: AlertResult = evaluate_alerts(
        items=items,
        previous_states=state.get("alerts") or {},
        now=now,
        settings=settings,
        digest_last_slot=state.get("digest_last_slot"),
    )
    LOGGER.info("Escalation produced %s alerts (digest=%s)", len(alert_result.alerts), alert_result.digest_due)

    calendar_result: Optional[Dict[str, Any]] = None
    calendar_state: Dict[str, Dict[str, str]] = dict(state.get("calendar") or {})
    calendar_enabled = settings.calendar_enabled and settings.calendar_configured
    if settings.calendar_enabled and not settings.calendar_configured:
        calendar_result = {
            "created": 0,
            "updated": 0,
            "unchanged": 0,
            "error": "not configured yet (missing GOOGLE_* secrets)",
        }
        errors.append("Google Calendar not configured; sync skipped.")
    elif calendar_enabled and not settings.dry_run:
        calendar_result = sync_calendar(items, settings, calendar_state, now)
        if calendar_result.get("error"):
            errors.append(f"Calendar: {calendar_result['error']}")
        LOGGER.info("Calendar sync: %s", calendar_result)
    elif settings.dry_run and calendar_enabled:
        calendar_result = {"created": 0, "updated": 0, "unchanged": 0, "error": "dry run - skipped"}

    reminder_result: Optional[Dict[str, Any]] = None
    reminder_state: Dict[str, Dict[str, str]] = dict(state.get("reminders") or {})
    if settings.reminders_enabled and not settings.calendar_configured:
        reminder_result = {
            "created": 0,
            "updated": 0,
            "unchanged": 0,
            "deleted": 0,
            "upcoming": 0,
            "error": "not configured yet (missing GOOGLE_* secrets)",
        }
        errors.append("Reminder calendar not configured; sync skipped.")
    elif settings.reminders_enabled and calendar_enabled:
        planned_reminders = build_reminders(items, settings, now)
        auth_failed = bool(calendar_result and calendar_result.get("error")) and "authentication failed" in str(
            (calendar_result or {}).get("error")
        )
        if settings.dry_run:
            reminder_result = {
                "created": 0,
                "updated": 0,
                "unchanged": 0,
                "deleted": 0,
                "upcoming": len(planned_reminders),
                "error": "dry run - skipped",
            }
        elif auth_failed:
            reminder_result = {
                "created": 0,
                "updated": 0,
                "unchanged": 0,
                "deleted": 0,
                "upcoming": len(planned_reminders),
                "error": (calendar_result or {}).get("error"),
            }
        else:
            reminder_result = sync_reminders(planned_reminders, settings, reminder_state, now)
            if reminder_result.get("error"):
                errors.append(f"Reminders: {reminder_result['error']}")
            LOGGER.info("Reminder sync: %s", reminder_result)

    digest_due = alert_result.digest_due or baseline
    digest_slot = alert_result.digest_slot or (
        current_digest_slot(now, settings).isoformat() if current_digest_slot(now, settings) else None
    )

    parts: List[str] = []
    pending_report = state.get("pending_report")
    if pending_report:
        parts.append(pending_report)

    if digest_due:
        parts.append(
            build_report(
                settings=settings,
                profile=profile,
                semester=semester,
                changes=changes,
                items=items,
                grades=grades,
                absences=absences,
                warnings=warnings_now,
                now=now,
                errors=errors,
                calendar_result=calendar_result,
                reminder_result=reminder_result,
                baseline=baseline,
            )
        )

    if alert_result.alerts:
        parts.append(build_alert_text(alert_result.alerts, now, tz))

    message = "\n\n".join(part.strip() for part in parts if part.strip())
    notification_due = bool(message)
    LOGGER.info("Notification due: %s (%s chars)", notification_due, len(message))

    if notification_due:
        settings.report_path.parent.mkdir(parents=True, exist_ok=True)
        settings.report_path.write_text(message + "\n", encoding="utf-8")
        if settings.dry_run or settings.init_state or args.console:
            print(message)
        else:
            notifier = build_notifier(settings)
            try:
                notifier.send(message)
                state["pending_report"] = None
                LOGGER.info("WhatsApp notification sent")
            except NotificationError as exc:
                LOGGER.error("WhatsApp delivery failed: %s", exc)
                state["pending_report"] = message
                alert_result.next_check_at = min(
                    alert_result.next_check_at or now,
                    now + timedelta(minutes=30),
                )
                _persist(
                    state,
                    store,
                    settings,
                    now,
                    items,
                    absences,
                    absences_ok,
                    grades,
                    grades_ok,
                    profile,
                    calendar_state,
                    reminder_state,
                    notifications,
                    messages,
                    notifications_ok,
                    messages_ok,
                    warnings_now,
                    alert_result.states,
                    alert_result.next_check_at,
                    state.get("digest_last_slot"),
                )
                return 1

    if digest_due and digest_slot:
        state["digest_last_slot"] = digest_slot

    _persist(
        state,
        store,
        settings,
        now,
        items,
        absences,
        absences_ok,
        grades,
        grades_ok,
        profile,
        calendar_state,
        reminder_state,
        notifications,
        messages,
        notifications_ok,
        messages_ok,
        warnings_now,
        alert_result.states,
        alert_result.next_check_at,
        state.get("digest_last_slot"),
    )

    if settings.dry_run:
        LOGGER.info("Dry run complete; state not written")
    return 0


def _persist(
    state: Dict[str, Any],
    store: StateStore,
    settings: Settings,
    now: datetime,
    items: List[AcademicItem],
    absences: Dict[str, AbsenceInfo],
    absences_ok: bool,
    grades: List[Dict[str, Any]],
    grades_ok: bool,
    profile: Dict[str, Any],
    calendar_state: Dict[str, Dict[str, str]],
    reminder_state: Dict[str, Dict[str, str]],
    notifications: List[PortalNotification],
    messages: List[PortalMessage],
    notifications_ok: bool,
    messages_ok: bool,
    warnings_now: int,
    alert_states: Dict[str, Dict[str, Any]],
    next_check_at: Optional[datetime],
    digest_slot: Optional[str],
) -> None:
    if settings.dry_run:
        return
    state["version"] = default_state()["version"]
    state["initialized"] = True
    state["last_run"] = now.isoformat()
    state["runs"] = int(state.get("runs") or 0) + 1
    state["profile"] = profile
    state["items"] = {item.key: item.to_state() for item in items}
    if absences_ok:
        state["absences"] = {code: info.to_state() for code, info in absences.items()}
    if grades_ok:
        state["grades"] = {str(row["key"]): row for row in grades if row.get("key")}
    state["warnings"] = warnings_now
    state["calendar"] = calendar_state
    state["reminders"] = reminder_state
    state["alerts"] = alert_states
    state["next_check_at"] = next_check_at.isoformat() if next_check_at else None
    state["digest_last_slot"] = digest_slot
    if notifications_ok:
        state["notifications"] = list(
            dict.fromkeys([n.notification_id for n in notifications] + list(state.get("notifications") or []))
        )[:500]
    if messages_ok:
        state["messages"] = list(
            dict.fromkeys([m.message_id for m in messages] + list(state.get("messages") or []))
        )[:500]
    store.save(state)


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
