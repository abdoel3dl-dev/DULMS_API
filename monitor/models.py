"""Normalised data models shared by the monitor modules."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from .dates import from_iso, iso


def _number(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


@dataclass
class AcademicItem:
    kind: str
    uid: str
    course_code: str
    course_name: str
    title: str
    start: Optional[datetime] = None
    end: Optional[datetime] = None
    grade: Optional[float] = None
    max_grade: Optional[float] = None
    url: str = ""
    details: Dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.uid}"

    @property
    def submitted(self) -> bool:
        return bool(self.details.get("submitted"))

    @property
    def late(self) -> bool:
        return bool(self.details.get("late"))

    @property
    def status_label(self) -> str:
        if self.submitted:
            return "submitted late" if self.late else "submitted"
        if self.end and self.end < datetime.now(self.end.tzinfo):
            return "not submitted - overdue"
        return "not submitted"

    @property
    def label(self) -> str:
        course = self.course_code or self.course_name
        return f"{course} - {self.title}" if course else self.title

    def fingerprint(self) -> str:
        payload = "|".join(
            [
                self.kind,
                self.uid,
                self.course_code,
                self.course_name,
                self.title,
                iso(self.start) or "",
                iso(self.end) or "",
                str(self.grade),
                str(self.max_grade),
            ]
        )
        return hashlib.sha1(payload.encode("utf-8")).hexdigest()

    def to_state(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "uid": self.uid,
            "course_code": self.course_code,
            "course_name": self.course_name,
            "title": self.title,
            "start": iso(self.start),
            "end": iso(self.end),
            "grade": self.grade,
            "max_grade": self.max_grade,
            "url": self.url,
            "details": self.details,
            "fingerprint": self.fingerprint(),
        }

    @classmethod
    def from_state(cls, data: Dict[str, Any], tz: ZoneInfo) -> "AcademicItem":
        return cls(
            kind=data.get("kind", ""),
            uid=str(data.get("uid", "")),
            course_code=data.get("course_code", ""),
            course_name=data.get("course_name", ""),
            title=data.get("title", ""),
            start=from_iso(data.get("start"), tz),
            end=from_iso(data.get("end"), tz),
            grade=_number(data.get("grade")),
            max_grade=_number(data.get("max_grade")),
            url=data.get("url", ""),
            details=data.get("details") or {},
        )


@dataclass
class AbsenceInfo:
    code: str
    name: str
    absent: int = 0
    attended: int = 0
    unknown: int = 0
    ratios: List[str] = field(default_factory=list)
    latest: Optional[datetime] = None

    @property
    def known(self) -> int:
        return self.absent + self.attended

    def ratio_text(self) -> str:
        return " / ".join(self.ratios)

    def to_state(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "absent": self.absent,
            "attended": self.attended,
            "unknown": self.unknown,
            "ratios": self.ratios,
            "latest": iso(self.latest),
        }

    @classmethod
    def from_state(cls, code: str, data: Dict[str, Any], tz: ZoneInfo) -> "AbsenceInfo":
        return cls(
            code=code,
            name=data.get("name", ""),
            absent=int(data.get("absent", 0)),
            attended=int(data.get("attended", 0)),
            unknown=int(data.get("unknown", 0)),
            ratios=list(data.get("ratios", [])),
            latest=from_iso(data.get("latest"), tz),
        )


@dataclass
class PortalNotification:
    notification_id: str
    text: str
    sender: str
    job: str = ""
    date: Optional[datetime] = None
    url: str = ""
    item_id: str = ""

    def to_state(self) -> Dict[str, Any]:
        return {
            "notification_id": self.notification_id,
            "text": self.text,
            "sender": self.sender,
            "job": self.job,
            "date": iso(self.date),
            "url": self.url,
            "item_id": self.item_id,
        }


@dataclass
class PortalMessage:
    message_id: str
    sender: str
    body: str
    date: Optional[datetime] = None
    direction: str = ""

    def to_state(self) -> Dict[str, Any]:
        return {
            "message_id": self.message_id,
            "sender": self.sender,
            "body": self.body,
            "date": iso(self.date),
            "direction": self.direction,
        }


@dataclass
class Change:
    kind: str
    title: str
    body: str = ""
    severity: str = "info"
    item_key: str = ""

    @property
    def sort_key(self) -> int:
        order = {
            "deadline_today": 0,
            "deadline": 1,
            "absence": 2,
            "warning": 3,
            "new_item": 4,
            "updated_item": 5,
            "grade": 6,
            "notification": 7,
            "message": 8,
        }
        return order.get(self.kind, 99)
