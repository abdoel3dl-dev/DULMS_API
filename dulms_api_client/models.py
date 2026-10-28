"""
DULMS API Client - Models representing students data returned from the portal
"""

from typing import Optional, List, Dict, Any

class StudentProfile:
    """Represents a student's profile and academic status."""
    
    def __init__(self, **kwargs):
        self.student_id = kwargs.get("student_id") or kwargs.get("Student_ID")
        self.faculty = kwargs.get("faculty") or kwargs.get("Faculty")
        self.student_name = kwargs.get("student_name") or kwargs.get("Student_Name")
        self.level = kwargs.get("level") or kwargs.get("Level")
        self.tp_hours = kwargs.get("tp_hours") or kwargs.get("TP_Hours")
        self.required_hours = kwargs.get("required_hours") or kwargs.get("RequiredHours")
        self.general_grade = kwargs.get("general_grade") or kwargs.get("Genral_Grade")
        self.semester_count = kwargs.get("semester_count") or kwargs.get("SemesterCount")
        self.absence_warnings_no = kwargs.get("absence_warnings_no") or kwargs.get("AbsenceWarningsNo")
        self.registered_courses_count = kwargs.get("registered_courses_count") or kwargs.get("RegisteredCoursesCount")
        self.suspended_count = kwargs.get("suspended_count") or kwargs.get("Suspended_Count")
        self.q_count = kwargs.get("q_count") or kwargs.get("Q_count")
        self.program = kwargs.get("program") or kwargs.get("Program")
        self.academic_guidance = kwargs.get("academic_guidance") or kwargs.get("AcademicGuidance")
        self.student_status1 = kwargs.get("student_status1") or kwargs.get("Student_Status1")
        self.student_status2 = kwargs.get("student_status2") or kwargs.get("Student_Status2")
        self.is_blocked = kwargs.get("is_blocked") if "is_blocked" in kwargs else kwargs.get("IsBlocked", False)
        self.photo_path = kwargs.get("photo_path") or kwargs.get("PhotoPath")

        # Dynamically set any other attributes
        for k, v in kwargs.items():
            if not hasattr(self, k):
                setattr(self, k, v)

    def __repr__(self) -> str:
        return (f"StudentProfile(student_id={self.student_id!r}, name={self.student_name!r}, "
                f"faculty={self.faculty!r}, level={self.level!r}, gpa={self.general_grade!r})")


class StudentGrades:
    """Represents a student's grades or final results."""
    
    def __init__(self, grades_data: Optional[List[List[str]]] = None, **kwargs):
        self.grades_data = grades_data or []
        for k, v in kwargs.items():
            setattr(self, k, v)

    def __repr__(self) -> str:
        return f"StudentGrades(rows={len(self.grades_data)})"


class StudentSchedule:
    """Represents a student's class schedule or study plan."""
    
    def __init__(self, schedule_data: Optional[List[List[str]]] = None, **kwargs):
        self.schedule_data = schedule_data or []
        for k, v in kwargs.items():
            setattr(self, k, v)

    def __repr__(self) -> str:
        return f"StudentSchedule(rows={len(self.schedule_data)})"


class StudentAttendance:
    """Represents a student's attendance records."""
    
    def __init__(self, attendance_data: Optional[List[List[str]]] = None, **kwargs):
        self.attendance_data = attendance_data or []
        for k, v in kwargs.items():
            setattr(self, k, v)

    def __repr__(self) -> str:
        return f"StudentAttendance(rows={len(self.attendance_data)})"


class StudentMessages:
    """Represents a message sent to or received by the student."""
    
    def __init__(self, **kwargs):
        self.user_id = kwargs.get("user_id") or kwargs.get("UserId")
        self.gender = kwargs.get("gender") or kwargs.get("Gender")
        self.name_en = kwargs.get("name_en") or kwargs.get("NameEn")
        self.job = kwargs.get("job") or kwargs.get("Job")
        self.message_type = kwargs.get("message_type") or kwargs.get("Type")
        self.message_id = kwargs.get("message_id") or kwargs.get("MessageId")
        self.message_date = kwargs.get("message_date") or kwargs.get("MessageDate")
        self.body = kwargs.get("body") or kwargs.get("Body")
        self.is_seen = kwargs.get("is_seen") if "is_seen" in kwargs else kwargs.get("IsSeen", False)
        self.message_dir = kwargs.get("message_dir") or kwargs.get("MessageDir")
        self.photo_path = kwargs.get("photo_path") or kwargs.get("PhotoPath")

        for k, v in kwargs.items():
            if not hasattr(self, k):
                setattr(self, k, v)

    def __repr__(self) -> str:
        sender_or_receiver = self.name_en or f"User {self.user_id}"
        body_preview = repr(self.body[:30]) if self.body else "''"
        return f"StudentMessages(message_id={self.message_id!r}, from/to={sender_or_receiver!r}, body_preview={body_preview})"


class StudentNotifications:
    """Represents a notification for the student."""
    
    def __init__(self, **kwargs):
        self.notification_id = kwargs.get("notification_id") or kwargs.get("NotificationId")
        self.notify_date = kwargs.get("notify_date") or kwargs.get("NotifyDate")
        self.notify_explain = kwargs.get("notify_explain") or kwargs.get("NotifyExplain")
        self.from_user_job = kwargs.get("from_user_job") or kwargs.get("FromUserJob")
        self.page_url = kwargs.get("page_url") or kwargs.get("PageUrl")
        self.item_id_fk = kwargs.get("item_id_fk") or kwargs.get("ItemId_FK")
        self.is_seen = kwargs.get("is_seen") if "is_seen" in kwargs else kwargs.get("IsSeen", False)
        self.from_user_id = kwargs.get("from_user_id") or kwargs.get("FromUserId")
        self.from_user_name = kwargs.get("from_user_name") or kwargs.get("FromUserName")
        self.from_user_gender = kwargs.get("from_user_gender") or kwargs.get("FromUserGender")
        self.photo_path = kwargs.get("photo_path") or kwargs.get("PhotoPath")

        for k, v in kwargs.items():
            if not hasattr(self, k):
                setattr(self, k, v)

    def __repr__(self) -> str:
        return f"StudentNotifications(notification_id={self.notification_id!r}, type={self.notify_explain!r}, from={self.from_user_name!r})"


class StudentAssignments:
    """Represents an assignment for the student."""
    
    def __init__(self, **kwargs):
        self.assignment_id = kwargs.get("assignment_id") or kwargs.get("AssignmentId") or kwargs.get("Id")
        self.title = kwargs.get("title") or kwargs.get("Title") or kwargs.get("AssignmentTitle")
        
        for k, v in kwargs.items():
            setattr(self, k, v)

    def __repr__(self) -> str:
        return f"StudentAssignments(id={self.assignment_id!r}, title={self.title!r})"


class StudentQuizzes:
    """Represents a quiz for the student."""
    
    def __init__(self, **kwargs):
        self.quiz_id = kwargs.get("quiz_id") or kwargs.get("QuizId") or kwargs.get("Id")
        self.title = kwargs.get("title") or kwargs.get("Title") or kwargs.get("QuizTitle")
        
        for k, v in kwargs.items():
            setattr(self, k, v)

    def __repr__(self) -> str:
        return f"StudentQuizzes(id={self.quiz_id!r}, title={self.title!r})"
