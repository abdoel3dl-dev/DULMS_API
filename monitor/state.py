"""Persistent monitor state with atomic writes."""

from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any, Dict

from .config import Settings
from .dates import from_iso

LOGGER = logging.getLogger(__name__)

STATE_VERSION = 2


def default_state() -> Dict[str, Any]:
    return {
        "version": STATE_VERSION,
        "initialized": False,
        "last_run": None,
        "runs": 0,
        "profile": {},
        "items": {},
        "absences": {},
        "notifications": [],
        "messages": [],
        "warnings": 0,
        "calendar": {},
        "reminders": {},
        "alerts": {},
        "digest_last_slot": None,
        "next_check_at": None,
        "pending_report": None,
    }


class StateStore:
    def __init__(self, settings: Settings):
        self.path = Path(settings.state_path)
        self.tz = settings.timezone

    def load(self) -> Dict[str, Any]:
        if not self.path.exists():
            return default_state()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            LOGGER.warning("Could not read state (%s); starting fresh", exc)
            return default_state()
        state = default_state()
        state.update(data)
        if state.get("version") not in {1, STATE_VERSION}:
            state["initialized"] = False
        state["version"] = STATE_VERSION
        return state

    def save(self, state: Dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(state, indent=2, ensure_ascii=False, sort_keys=True)
        handle, tmp_name = tempfile.mkstemp(dir=str(self.path.parent), suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as tmp:
                tmp.write(payload)
            os.replace(tmp_name, self.path)
        finally:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)

    def previous_times(self, state: Dict[str, Any], key: str):
        return from_iso(state.get(key), self.tz)
