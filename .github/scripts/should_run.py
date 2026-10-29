"""Cheap gate for the 30-minute workflow.

The monitor writes ``next_check_at`` into its state file. This script runs
before installing dependencies so most scheduled runs cost only a few seconds.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path


def _truthy(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _emit(run: bool, reason: str) -> None:
    print(f"{reason} -> run={str(run).lower()}")
    output = os.getenv("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"run={'true' if run else 'false'}\n")


def main() -> None:
    if _truthy("FORCE_RUN"):
        _emit(True, "forced")
        return
    if _truthy("INIT_STATE"):
        _emit(True, "init state")
        return

    path = Path(os.getenv("STATE_PATH", "_state/state/state.json"))
    if not path.exists():
        _emit(True, f"no state at {path}")
        return
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        _emit(True, f"unreadable state ({exc})")
        return

    if not state.get("initialized"):
        _emit(True, "state not initialized")
        return
    if state.get("pending_report"):
        _emit(True, "retrying unsent report")
        return

    raw = state.get("next_check_at")
    if not raw:
        _emit(True, "no next_check_at")
        return
    try:
        next_at = datetime.fromisoformat(raw)
    except ValueError:
        _emit(True, f"invalid next_check_at ({raw})")
        return
    if next_at.tzinfo is None:
        next_at = next_at.replace(tzinfo=timezone.utc)

    now = datetime.now(timezone.utc)
    _emit(now >= next_at, f"now={now.isoformat()} next={next_at.isoformat()}")


if __name__ == "__main__":
    main()
