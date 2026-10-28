"""Entry point for the scheduled DULMS monitor."""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import replace
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from .config import ConfigError, Settings
from .diff import compute_changes
from .gcal import sync_calendar
from .models import AbsenceInfo, AcademicItem, PortalMessage, PortalNotification
from .notify import ConsoleNotifier, NotificationError, build_notifier
from .portal import Portal
from .report import build_report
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
    parser = argparse.ArgumentParser(description="DULMS twice-daily monitor")
    parser.add_argument("--dry-run", action="store_true", help="Print the report without sending or saving state")
    parser.add_argument("--init-state", action="store_true", help="Seed state as a baseline without WhatsApp alerts")
    parser.add_argument("--console", action="store_true", help="Force printing the WhatsApp message to stdout")
    return parser.parse_args(argv)


def _collect(previous_items: Dict[str, Any], tz, errors: List[str]) -> List[AcademicItem]:
    return [AcademicItem.from_state(data, tz) for data in previous_items.values()]


def run(argv: Optional[List[str]] = None) -> int:
    args = _parse_args(argv)
    _configure_logging()

    try:
        settings = Settings.from_env()
        settings = replace(
            settings,
            dry_run=args.dry_run or settings.dry_run,
            init_state=args.init_state or settings.init_state,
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
            items.extend(
                item
                for item in _collect(previous_items, tz, errors)
                if item.kind == kind
            )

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

    previous_absences = state.get("absences") or {}
    warnings_before = int(state.get("warnings") or 0)
    warnings_now = int(profile.get("absence_warnings") or warnings_before)

    changes = compute_changes(
        items=items,
        previous_items=previous_items,
        absences=absences,
        previous_absences=previous_absences,
        notifications=notifications if notifications_ok else [],
        seen_notifications=state.get("notifications") or [],
        messages=messages if messages_ok else [],
        seen_messages=state.get("messages") or [],
        warnings_now=warnings_now,
        warnings_before=warnings_before,
        now=now,
        tz=tz,
        window_days=settings.deadline_window_days,
        baseline=baseline,
    )
    LOGGER.info("Detected %s changes", len(changes))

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
        calendar_result = {"created": 0, "updated": 0, "unchanged": 0, "error": "dry run - skipped", "skipped": 1}

    report = build_report(
        settings=settings,
        profile=profile,
        semester=semester,
        changes=changes,
        items=items,
        absences=absences,
        warnings=warnings_now,
        now=now,
        errors=errors,
        calendar_result=calendar_result,
        baseline=baseline,
    )

    settings.report_path.parent.mkdir(parents=True, exist_ok=True)
    settings.report_path.write_text(report, encoding="utf-8")

    if settings.dry_run or args.console or settings.init_state:
        print(report)
    else:
        pending = state.get("pending_report")
        payload = f"{pending}\n\n{report}" if pending else report
        notifier = build_notifier(settings)
        try:
            notifier.send(payload)
            state["pending_report"] = None
            LOGGER.info("WhatsApp report sent")
        except NotificationError as exc:
            LOGGER.error("WhatsApp delivery failed: %s", exc)
            state["pending_report"] = payload
            if notifications_ok:
                state["notifications"] = list(
                    dict.fromkeys([n.notification_id for n in notifications] + list(state.get("notifications") or []))
                )[:500]
            if messages_ok:
                state["messages"] = list(
                    dict.fromkeys([m.message_id for m in messages] + list(state.get("messages") or []))
                )[:500]
            _persist(state, store, settings, now, items, absences, absences_ok, profile, calendar_state, notifications, messages, notifications_ok, messages_ok, warnings_now)
            return 1

    _persist(state, store, settings, now, items, absences, absences_ok, profile, calendar_state, notifications, messages, notifications_ok, messages_ok, warnings_now)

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
    profile: Dict[str, Any],
    calendar_state: Dict[str, Dict[str, str]],
    notifications: List[PortalNotification],
    messages: List[PortalMessage],
    notifications_ok: bool,
    messages_ok: bool,
    warnings_now: int,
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
    state["warnings"] = warnings_now
    state["calendar"] = calendar_state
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
