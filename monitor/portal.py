"""DULMS portal access layer producing normalised monitor data."""

from __future__ import annotations

import hashlib
import logging
import re
import time
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

from dulms_api_client.client import AuthenticationError, DULMSClient

from .config import Settings
from .dates import parse_portal_date, parse_portal_datetime
from .models import AbsenceInfo, AcademicItem, PortalMessage, PortalNotification

LOGGER = logging.getLogger(__name__)

_RATIO_RE = re.compile(r"Abs:\s*(\d+)\s*(?:of|/)\s*(\d+)", re.IGNORECASE)


def _first(value: Any) -> str:
    if isinstance(value, (list, tuple)):
        return str(value[0]) if value else ""
    return "" if value is None else str(value)


def _number(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class Portal:
    """Thin, resilient wrapper around :class:`DULMSClient`."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = DULMSClient(base_url=settings.base_url)
        self.tz = settings.timezone
        self.base_url = settings.base_url.rstrip("/")

    # ------------------------------------------------------------------ auth
    def login(self, attempts: int = 3) -> None:
        last_error: Optional[Exception] = None
        for attempt in range(1, attempts + 1):
            try:
                self.client.login(self.settings.username, self.settings.password)
                LOGGER.info("Authenticated with DULMS (attempt %s)", attempt)
                return
            except (AuthenticationError, OSError, RuntimeError) as exc:
                last_error = exc
                LOGGER.warning("Login attempt %s/%s failed: %s", attempt, attempts, exc)
                if attempt < attempts:
                    time.sleep(5 * attempt)
        raise RuntimeError(f"DULMS login failed after {attempts} attempts: {last_error}")

    def _get(self, endpoint: str):
        return self.client._make_request(endpoint)

    def get_json(self, endpoint: str) -> Any:
        response = self._get(endpoint)
        response.raise_for_status()
        return response.json()

    # --------------------------------------------------------------- profile
    def fetch_profile(self) -> Dict[str, Any]:
        profile = self.client.get_profile()
        return {
            "student_id": profile.student_id,
            "name": profile.student_name,
            "faculty": profile.faculty,
            "level": profile.level,
            "program": profile.program,
            "semester_count": profile.semester_count,
            "absence_warnings": _number(profile.absence_warnings_no) or 0,
            "registered_courses": _number(profile.registered_courses_count) or 0,
            "student_status": profile.student_status1 or profile.student_status2 or "",
        }

    def fetch_semester(self) -> str:
        try:
            return self.client.get_current_semester()
        except Exception as exc:  # pragma: no cover - defensive
            LOGGER.warning("Could not read current semester: %s", exc)
            return ""

    # -------------------------------------------------------------- academics
    def fetch_assignments(self) -> List[AcademicItem]:
        payload = self.get_json("/Assignment/GetStudentAssignments")
        items: List[AcademicItem] = []
        for course in payload or []:
            code = _first(course.get("CourseCode"))
            name = course.get("CourseName") or ""
            for assignment in course.get("Data") or []:
                uid = assignment.get("AssignmentId")
                if uid is None:
                    continue
                title = (assignment.get("AssignmentName") or "Assignment").strip()
                items.append(
                    AcademicItem(
                        kind="assignment",
                        uid=str(uid),
                        course_code=code,
                        course_name=name,
                        title=title,
                        start=parse_portal_datetime(assignment.get("StartDate"), self.tz),
                        end=parse_portal_datetime(assignment.get("EndDate"), self.tz),
                        grade=_number(assignment.get("Grade")),
                        max_grade=_number(assignment.get("MaximumGrade")),
                        url=f"{self.base_url}/Assignment/AssignmentStudentList",
                        details={
                            "submitted": assignment.get("AssignmentAnswerId") is not None,
                            "late": bool(assignment.get("IsLate")),
                            "ended": bool(assignment.get("IsEnded")),
                            "answer_id": assignment.get("AssignmentAnswerId"),
                            "remaining": assignment.get("RemainingTime"),
                        },
                    )
                )
        return items

    def fetch_quizzes(self) -> List[AcademicItem]:
        payload = self.get_json("/Quizzes/GetStudentQuizzes")
        items: List[AcademicItem] = []
        for quiz in payload or []:
            uid = quiz.get("Quiz_Id")
            if uid is None:
                continue
            items.append(
                AcademicItem(
                    kind="quiz",
                    uid=str(uid),
                    course_code=quiz.get("Code") or "",
                    course_name=quiz.get("Name") or "",
                    title=(quiz.get("QuizName") or "Quiz").strip(),
                    start=parse_portal_datetime(quiz.get("StartDate"), self.tz),
                    end=parse_portal_datetime(quiz.get("EndDate"), self.tz),
                    grade=_number(quiz.get("Grade")),
                    max_grade=_number(quiz.get("MaxGrade")),
                    url=f"{self.base_url}/Quizzes/StudentQuizzes",
                    details={
                        "submitted": bool(quiz.get("AttemptsNo")),
                        "in_progress": bool(quiz.get("Inprogress")),
                        "ended": bool(quiz.get("IsEnded")),
                        "started": bool(quiz.get("IsStarted")),
                        "attempts": quiz.get("AttemptsNo"),
                        "remaining": quiz.get("RemainingTime"),
                    },
                )
            )
        return items

    def fetch_exams(self) -> List[AcademicItem]:
        payload = self.get_json("/StudentExamSchedual/RepoData_StudentExamSchedule")
        rows = self._flatten_rows(payload)
        items: List[AcademicItem] = []
        for index, row in enumerate(rows):
            lower = {str(key).lower(): value for key, value in row.items()}
            course_name = (
                lower.get("coursename")
                or lower.get("course_name")
                or lower.get("coursetitle")
                or lower.get("name")
                or ""
            )
            code = lower.get("code") or lower.get("coursecode") or ""
            date_value = (
                lower.get("examdate")
                or lower.get("date")
                or lower.get("exam_date")
                or lower.get("startdate")
            )
            start = parse_portal_datetime(date_value, self.tz)
            start_time = lower.get("starttime") or lower.get("timefrom") or lower.get("fromtime")
            end_time = lower.get("endtime") or lower.get("timeto") or lower.get("totime")
            if start is not None and start_time:
                start = self._combine_time(start, str(start_time))
            end = None
            if start is not None and end_time:
                end = self._combine_time(start, str(end_time))
            if end is None:
                end = start
            title = (
                lower.get("examname")
                or lower.get("examtitle")
                or lower.get("examtype")
                or lower.get("type")
                or "Exam"
            )
            title = str(title).strip() or "Exam"
            uid = lower.get("examid") or lower.get("id") or lower.get("examscheduleid")
            if uid is None:
                uid = hashlib.sha1(
                    f"{code}|{course_name}|{title}|{date_value}|{start_time}".encode("utf-8")
                ).hexdigest()[:16]
            room = lower.get("classroomname") or lower.get("hall") or lower.get("room") or ""
            items.append(
                AcademicItem(
                    kind="exam",
                    uid=str(uid),
                    course_code=str(code),
                    course_name=str(course_name),
                    title=title,
                    start=start,
                    end=end,
                    url=f"{self.base_url}/StudentExamSchedual/examsschedule",
                    details={"room": str(room), "raw_index": index},
                )
            )
        return items

    def fetch_grades(self) -> List[Dict[str, Any]]:
        """Read the Grades Book as opaque rows for change detection only."""
        rows = self.client.get_grades().grades_data
        result: List[Dict[str, Any]] = []
        for row in rows or []:
            values = [str(value).strip() for value in row]
            if not any(values):
                continue
            fingerprint = hashlib.sha1("|".join(values).encode("utf-8")).hexdigest()
            result.append({"key": fingerprint, "values": values})
        return result

    @staticmethod
    def _flatten_rows(payload: Any) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        if isinstance(payload, list):
            for entry in payload:
                if isinstance(entry, dict) and isinstance(entry.get("Data"), list):
                    rows.extend(item for item in entry["Data"] if isinstance(item, dict))
                elif isinstance(entry, dict):
                    rows.append(entry)
        return rows

    def _combine_time(self, day: datetime, raw_time: str) -> Optional[datetime]:
        for fmt in ("%I:%M %p", "%H:%M", "%I:%M%p", "%H:%M:%S"):
            try:
                parsed = datetime.strptime(raw_time.strip(), fmt)
                return day.replace(hour=parsed.hour, minute=parsed.minute, second=0, microsecond=0)
            except ValueError:
                continue
        return day

    # ------------------------------------------------------------- attendance
    def fetch_absences(self) -> Dict[str, AbsenceInfo]:
        payload = self.get_json("/SemesterWorks/Report_StudentAllAbs")
        summary: Dict[str, AbsenceInfo] = {}
        for row in payload or []:
            code = str(row.get("Code") or "")
            if not code:
                continue
            entry = summary.setdefault(code, AbsenceInfo(code=code, name=row.get("Name") or ""))
            is_absent = row.get("IsAbsent")
            if is_absent is True:
                entry.absent += 1
            elif is_absent is False:
                entry.attended += 1
            else:
                entry.unknown += 1
            ratio = row.get("AbsentRatio")
            if ratio:
                for match in _RATIO_RE.findall(str(ratio)):
                    label = f"{match[0]}/{match[1]}"
                    if label not in entry.ratios:
                        entry.ratios.append(label)
            date = parse_portal_date(row.get("LectureDate"), self.tz)
            if date and (entry.latest is None or date > entry.latest):
                entry.latest = date
        return summary

    # ------------------------------------------------------------ notifications
    def fetch_notifications(self) -> List[PortalNotification]:
        payload = self.get_json("/Notifications/GetStudentLatestNotifications")
        items = []
        for row in payload or []:
            page = row.get("PageUrl") or ""
            url = f"{self.base_url}{page}" if page.startswith("/") else page
            items.append(
                PortalNotification(
                    notification_id=str(row.get("NotificationId")),
                    text=str(row.get("NotifyExplain") or "").strip(),
                    sender=str(row.get("FromUserName") or "").strip(),
                    job=str(row.get("FromUserJob") or "").strip(),
                    date=parse_portal_datetime(row.get("NotifyDate"), self.tz),
                    url=url,
                    item_id=str(row.get("ItemId_FK") or ""),
                )
            )
        return items

    def fetch_messages(self) -> List[PortalMessage]:
        payload = self.get_json("/Messages/GetStudentLatestMessages")
        items = []
        for row in payload or []:
            items.append(
                PortalMessage(
                    message_id=str(row.get("MessageId")),
                    sender=str(row.get("NameEn") or "").strip(),
                    body=str(row.get("Body") or "").strip(),
                    date=parse_portal_datetime(row.get("MessageDate"), self.tz),
                    direction=str(row.get("MessageDir") or ""),
                )
            )
        return items
