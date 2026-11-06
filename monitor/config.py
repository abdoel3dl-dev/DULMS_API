"""Environment-driven configuration for the DULMS monitor."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover - Python < 3.9
    from backports.zoneinfo import ZoneInfo  # type: ignore


def _env(name: str, default: Optional[str] = None) -> Optional[str]:
    value = os.getenv(name)
    if value is None:
        return default
    value = value.strip()
    return value or default


def _env_bool(name: str, default: bool) -> bool:
    raw = _env(name)
    if raw is None:
        return default
    return raw.lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    username: str
    password: str
    base_url: str = "https://dulms.deltauniv.edu.eg"
    timezone_name: str = "Africa/Cairo"
    state_path: Path = Path("state/state.json")
    report_path: Path = Path("reports/latest.md")

    whatsapp_provider: str = "console"
    whatsapp_phone: Optional[str] = None
    callmebot_apikey: Optional[str] = None
    twilio_account_sid: Optional[str] = None
    twilio_auth_token: Optional[str] = None
    twilio_from: Optional[str] = None
    meta_access_token: Optional[str] = None
    meta_phone_number_id: Optional[str] = None

    calendar_enabled: bool = False
    google_client_id: Optional[str] = None
    google_client_secret: Optional[str] = None
    google_refresh_token: Optional[str] = None
    google_calendar_id: str = "primary"
    calendar_lookahead_days: int = 60
    calendar_lookback_days: int = 3

    deadline_window_days: int = 2
    alerts_enabled: bool = True
    quiet_start: str = "23:00"
    quiet_end: str = "06:30"
    digest_times: str = "07:00,19:00"
    refresh_interval_minutes: int = 120
    pending_horizon_days: int = 14
    reminders_enabled: bool = True
    reminder_horizon_days: int = 3
    dry_run: bool = False
    init_state: bool = False
    force_run: bool = False

    timezone: ZoneInfo = field(init=False, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "timezone", ZoneInfo(self.timezone_name))

    @classmethod
    def from_env(cls) -> "Settings":
        provider = (_env("WHATSAPP_PROVIDER", "console") or "console").lower()
        return cls(
            username=_env("DULMS_USERNAME", "") or "",
            password=_env("DULMS_PASSWORD", "") or "",
            base_url=_env("DULMS_BASE_URL", "https://dulms.deltauniv.edu.eg") or "",
            timezone_name=_env("REPORT_TIMEZONE", "Africa/Cairo") or "Africa/Cairo",
            state_path=Path(_env("STATE_PATH", "state/state.json") or "state/state.json"),
            report_path=Path(_env("REPORT_PATH", "reports/latest.md") or "reports/latest.md"),
            whatsapp_provider=provider,
            whatsapp_phone=_env("WHATSAPP_PHONE"),
            callmebot_apikey=_env("CALLMEBOT_APIKEY"),
            twilio_account_sid=_env("TWILIO_ACCOUNT_SID"),
            twilio_auth_token=_env("TWILIO_AUTH_TOKEN"),
            twilio_from=_env("TWILIO_FROM"),
            meta_access_token=_env("META_ACCESS_TOKEN"),
            meta_phone_number_id=_env("META_PHONE_NUMBER_ID"),
            calendar_enabled=_env_bool("CALENDAR_ENABLED", True),
            google_client_id=_env("GOOGLE_CLIENT_ID"),
            google_client_secret=_env("GOOGLE_CLIENT_SECRET"),
            google_refresh_token=_env("GOOGLE_REFRESH_TOKEN"),
            google_calendar_id=_env("GOOGLE_CALENDAR_ID", "primary") or "primary",
            calendar_lookahead_days=_env_int("CALENDAR_LOOKAHEAD_DAYS", 60),
            calendar_lookback_days=_env_int("CALENDAR_LOOKBACK_DAYS", 3),
            deadline_window_days=_env_int("DEADLINE_WINDOW_DAYS", 2),
            alerts_enabled=_env_bool("ALERTS_ENABLED", True),
            quiet_start=_env("QUIET_START", "23:00") or "23:00",
            quiet_end=_env("QUIET_END", "06:30") or "06:30",
            digest_times=_env("DIGEST_TIMES", "07:00,19:00") or "07:00,19:00",
            refresh_interval_minutes=_env_int("REFRESH_INTERVAL_MINUTES", 120),
            pending_horizon_days=_env_int("PENDING_HORIZON_DAYS", 14),
            reminders_enabled=_env_bool("REMINDERS_ENABLED", True),
            reminder_horizon_days=_env_int("REMINDER_HORIZON_DAYS", 3),
            dry_run=_env_bool("DRY_RUN", False),
            init_state=_env_bool("INIT_STATE", False),
            force_run=_env_bool("FORCE_RUN", False),
        )

    def validate(self) -> None:
        if not self.username or not self.password:
            raise ConfigError("DULMS_USERNAME and DULMS_PASSWORD are required.")
        if self.whatsapp_provider == "callmebot":
            if not self.whatsapp_phone or not self.callmebot_apikey:
                raise ConfigError("WHATSAPP_PHONE and CALLMEBOT_APIKEY are required for CallMeBot.")
        elif self.whatsapp_provider == "twilio":
            if not (self.twilio_account_sid and self.twilio_auth_token and self.twilio_from and self.whatsapp_phone):
                raise ConfigError("Twilio settings are incomplete.")
        elif self.whatsapp_provider == "meta":
            if not (self.meta_access_token and self.meta_phone_number_id and self.whatsapp_phone):
                raise ConfigError("Meta WhatsApp settings are incomplete.")
        elif self.whatsapp_provider not in {"console", "none"}:
            raise ConfigError(f"Unknown WHATSAPP_PROVIDER: {self.whatsapp_provider}")

    @property
    def calendar_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret and self.google_refresh_token)


class ConfigError(RuntimeError):
    pass
