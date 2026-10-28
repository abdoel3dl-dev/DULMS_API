"""
DULMS API Client - Main client class for Delta University Learning Management System
"""

import requests
from bs4 import BeautifulSoup
from typing import Optional, Dict, Any, List
from .models import (
    StudentProfile,
    StudentGrades,
    StudentSchedule,
    StudentAttendance,
    StudentMessages,
    StudentNotifications,
    StudentAssignments,
    StudentQuizzes,
)


class DULMSClient:
    """
    Main client for interacting with the DULMS portal.

    Usage:
        client = DULMSClient()
        client.login("YOUR_STUDENT_ID", "YOUR_PASSWORD")

        profile = client.get_profile()
        grades = client.get_grades()
    """

    BASE_URL = "https://dulms.deltauniv.edu.eg"

    def __init__(self, base_url: Optional[str] = None):
        """
        Initialize the DULMS client.

        Args:
            base_url: Optional custom base URL (defaults to official DULMS URL)
        """
        self.base_url = base_url or self.BASE_URL
        self.session = requests.Session()
        self._authenticated = False
        self._cookies: Dict[str, str] = {}

    def _get_viewstate_data(self, url: str) -> Dict[str, str]:
        """Extract ASP.NET VIEWSTATE data from login page."""
        response = self.session.get(url)
        soup = BeautifulSoup(response.text, "html.parser")

        viewstate_inputs = {
            "__VIEWSTATE": "",
            "__VIEWSTATEGENERATOR": "",
            "__EVENTVALIDATION": "",
        }

        for key in viewstate_inputs:
            element = soup.find("input", {"id": key})
            if element:
                viewstate_inputs[key] = element.get("value", "")

        return viewstate_inputs

    def login(self, username: str, password: str) -> "DULMSClient":
        """
        Authenticate with the DULMS portal.

        Args:
            username: Student ID (e.g., "12345678")
            password: Student password

        Returns:
            Self for method chaining

        Raises:
            AuthenticationError: If login fails
        """
        login_url = f"{self.base_url}/Login.aspx"

        viewstate = self._get_viewstate_data(login_url)

        data = {
            "__VIEWSTATE": viewstate["__VIEWSTATE"],
            "__VIEWSTATEGENERATOR": viewstate["__VIEWSTATEGENERATOR"],
            "__EVENTVALIDATION": viewstate["__EVENTVALIDATION"],
            "txtname": username,
            "Type": "1",
            "txtPass": password,
            "Button1": "Login",
        }

        response = self.session.post(login_url, data=data, allow_redirects=True)

        if response.status_code != 200 or "Login" in response.url:
            raise AuthenticationError("Login failed. Please check your credentials.")

        self._authenticated = True
        self._cookies = self.session.cookies.get_dict()

        return self

    def _make_request(self, endpoint: str, method: str = "GET", **kwargs) -> requests.Response:
        """Make an authenticated request to an API endpoint."""
        if not self._authenticated:
            raise RuntimeError("Not authenticated. Call login() first.")

        url = f"{self.base_url}{endpoint}"
        return self.session.request(method, url, **kwargs)

    # ==================== Profile Methods ====================

    def get_profile(self) -> StudentProfile:
        """
        Get student profile and academic data.

        Returns:
            StudentProfile object with student information
        """
        response = self._make_request("/Profile/GetStudentAcademicData")
        data = response.json()[0] if response.json() else {}

        return StudentProfile(
            student_id=data.get("Student_ID"),
            faculty=data.get("Faculty"),
            student_name=data.get("Student_Name"),
            level=data.get("Level"),
            tp_hours=data.get("TP_Hours"),
            required_hours=data.get("RequiredHours"),
            general_grade=data.get("Genral_Grade"),
            semester_count=data.get("SemesterCount"),
            absence_warnings_no=data.get("AbsenceWarningsNo"),
            registered_courses_count=data.get("RegisteredCoursesCount"),
            suspended_count=data.get("Suspended_Count"),
            q_count=data.get("Q_count"),
            program=data.get("Program"),
            academic_guidance=data.get("AcademicGuidance"),
            student_status1=data.get("Student_Status1"),
            student_status2=data.get("Student_Status2"),
            is_blocked=data.get("IsBlocked"),
            photo_path=data.get("PhotoPath"),
        )

    def get_current_semester(self) -> str:
        """Get the current semester name."""
        response = self._make_request("/Profile/Gettime")
        data = response.json()
        return data.get("CurrentSemesterName", [""])[0]

    def get_absence_warnings(self) -> int:
        """Get the number of absence warnings."""
        response = self._make_request("/Profile/GetStudentsAbsenceWarningsNumber")
        data = response.json()
        return 1 if data.get("Data") else 0

    # ==================== Grades Methods ====================

    def get_grades(self) -> StudentGrades:
        """
        Get student grades and academic records.

        Returns:
            StudentGrades object with grade information
        """
        response = self._make_request("/GradeBook/StudentGradeBook")
        soup = BeautifulSoup(response.text, "html.parser")

        # Parse grade data from HTML tables
        grades_data = []
        tables = soup.find_all("table")

        for table in tables:
            rows = table.find_all("tr")
            for row in rows[1:]:  # Skip header
                cells = row.find_all(["td", "th"])
                if cells:
                    grades_data.append([cell.get_text(strip=True) for cell in cells])

        return StudentGrades(grades_data=grades_data)

    def get_final_results(self) -> StudentGrades:
        """
        Get final academic results.

        Returns:
            StudentGrades object with final results
        """
        response = self._make_request("/FinalResult/Results")
        soup = BeautifulSoup(response.text, "html.parser")

        grades_data = []
        tables = soup.find_all("table")

        for table in tables:
            rows = table.find_all("tr")
            for row in rows[1:]:
                cells = row.find_all(["td", "th"])
                if cells:
                    grades_data.append([cell.get_text(strip=True) for cell in cells])

        return StudentGrades(grades_data=grades_data)

    # ==================== Schedule Methods ====================

    def get_schedule(self) -> StudentSchedule:
        """
        Get student class schedule.

        Returns:
            StudentSchedule object with schedule information
        """
        response = self._make_request("/StudentSchedual/Schedual")
        soup = BeautifulSoup(response.text, "html.parser")

        schedule_data = []
        tables = soup.find_all("table")

        for table in tables:
            rows = table.find_all("tr")
            for row in rows[1:]:
                cells = row.find_all(["td", "th"])
                if cells:
                    schedule_data.append([cell.get_text(strip=True) for cell in cells])

        return StudentSchedule(schedule_data=schedule_data)

    def get_exam_schedule(self) -> StudentSchedule:
        """
        Get student exam schedule.

        Returns:
            StudentSchedule object with exam information
        """
        response = self._make_request("/StudentExamSchedual/examsschedule")
        soup = BeautifulSoup(response.text, "html.parser")

        schedule_data = []
        tables = soup.find_all("table")

        for table in tables:
            rows = table.find_all("tr")
            for row in rows[1:]:
                cells = row.find_all(["td", "th"])
                if cells:
                    schedule_data.append([cell.get_text(strip=True) for cell in cells])

        return StudentSchedule(schedule_data=schedule_data)

    # ==================== Attendance Methods ====================

    def get_attendance(self) -> StudentAttendance:
        """
        Get student attendance records.

        Returns:
            StudentAttendance object with attendance information
        """
        response = self._make_request("/SemesterWorks/absence")
        soup = BeautifulSoup(response.text, "html.parser")

        attendance_data = []
        tables = soup.find_all("table")

        for table in tables:
            rows = table.find_all("tr")
            for row in rows[1:]:
                cells = row.find_all(["td", "th"])
                if cells:
                    attendance_data.append([cell.get_text(strip=True) for cell in cells])

        return StudentAttendance(attendance_data=attendance_data)

    # ==================== Messages Methods ====================

    def get_messages(self) -> List[StudentMessages]:
        """
        Get student messages from instructors.

        Returns:
            List of StudentMessages objects
        """
        response = self._make_request("/Messages/GetStudentLatestMessages")
        data = response.json()

        messages = []
        for item in data:
            messages.append(StudentMessages(
                user_id=item.get("UserId"),
                gender=item.get("Gender"),
                name_en=item.get("NameEn"),
                job=item.get("Job"),
                message_type=item.get("Type"),
                message_id=item.get("MessageId"),
                message_date=item.get("MessageDate"),
                body=item.get("Body"),
            ))

        return messages

    def get_message_details(self, message_id: int) -> StudentMessages:
        """
        Get detailed information about a specific message.

        Args:
            message_id: The message ID

        Returns:
            StudentMessages object with message details
        """
        response = self._make_request(f"/Messages/Message/{message_id}")
        data = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}

        return StudentMessages(**data) if data else StudentMessages()

    # ==================== Notifications Methods ====================

    def get_notifications(self) -> List[StudentNotifications]:
        """
        Get student notifications.

        Returns:
            List of StudentNotifications objects
        """
        response = self._make_request("/Notifications/GetStudentLatestNotifications")
        data = response.json()

        notifications = []
        for item in data:
            notifications.append(StudentNotifications(
                notification_id=item.get("NotificationId"),
                notify_date=item.get("NotifyDate"),
                notify_explain=item.get("NotifyExplain"),
                from_user_job=item.get("FromUserJob"),
                page_url=item.get("PageUrl"),
                item_id_fk=item.get("ItemId_FK"),
                is_seen=item.get("IsSeen"),
                from_user_id=item.get("FromUserId"),
                from_user_name=item.get("FromUserName"),
                from_user_gender=item.get("FromUserGender"),
                photo_path=item.get("PhotoPath"),
            ))

        return notifications

    def mark_notification_seen(self, notification_id: int) -> bool:
        """
        Mark a notification as seen.

        Args:
            notification_id: The notification ID

        Returns:
            True if successful
        """
        response = self._make_request(
            f"/Notifications/SetNotificationSeen",
            method="POST",
            json={"NotificationId": notification_id}
        )
        return response.status_code == 200

    # ==================== Assignments Methods ====================

    def get_assignments(self) -> List[StudentAssignments]:
        """
        Get student assignments.

        Returns:
            List of StudentAssignments objects
        """
        response = self._make_request("/Assignment/GetStudentAssignments")
        data = response.json()

        assignments = []
        for item in data:
            assignments.append(StudentAssignments(**item))

        return assignments

    # ==================== Quizzes Methods ====================

    def get_quizzes(self) -> List[StudentQuizzes]:
        """
        Get student quizzes.

        Returns:
            List of StudentQuizzes objects
        """
        response = self._make_request("/Quizzes/GetStudentQuizzes")
        data = response.json()

        quizzes = []
        for item in data:
            quizzes.append(StudentQuizzes(**item))

        return quizzes

    # ==================== Course Methods ====================

    def get_course_history(self) -> StudentGrades:
        """
        Get student course history.

        Returns:
            StudentGrades object with course history
        """
        response = self._make_request("/CourseHistory/History")
        soup = BeautifulSoup(response.text, "html.parser")

        history_data = []
        tables = soup.find_all("table")

        for table in tables:
            rows = table.find_all("tr")
            for row in rows[1:]:
                cells = row.find_all(["td", "th"])
                if cells:
                    history_data.append([cell.get_text(strip=True) for cell in cells])

        return StudentGrades(grades_data=history_data)

    def get_program_chart(self) -> StudentSchedule:
        """
        Get program study plan/chart.

        Returns:
            StudentSchedule object with program chart
        """
        response = self._make_request("/CourseHistory/ProgramChart")
        soup = BeautifulSoup(response.text, "html.parser")

        chart_data = []
        tables = soup.find_all("table")

        for table in tables:
            rows = table.find_all("tr")
            for row in rows[1:]:
                cells = row.find_all(["td", "th"])
                if cells:
                    chart_data.append([cell.get_text(strip=True) for cell in cells])

        return StudentSchedule(schedule_data=chart_data)

    # ==================== Financial Methods ====================

    def get_financial_statement(self) -> Dict[str, Any]:
        """
        Get student financial statement.

        Returns:
            Dictionary with financial data
        """
        response = self._make_request("/Financial/StudentStatement")
        soup = BeautifulSoup(response.text, "html.parser")

        data = {}
        tables = soup.find_all("table")

        for table in tables:
            rows = table.find_all("tr")
            for row in rows:
                cells = row.find_all(["td", "th"])
                if cells:
                    cell_text = [c.get_text(strip=True) for c in cells]
                    if len(cell_text) >= 2:
                        key = cell_text[0]
                        value = cell_text[1:] if len(cell_text) > 2 else cell_text[1]
                        data[key] = value

        return data

    def get_student_balances(self) -> Dict[str, Any]:
        """
        Get student account balances.

        Returns:
            Dictionary with balance information
        """
        response = self._make_request("/Financial/StudentBalances")
        soup = BeautifulSoup(response.text, "html.parser")

        data = {}
        tables = soup.find_all("table")

        for table in tables:
            rows = table.find_all("tr")
            for row in rows:
                cells = row.find_all(["td", "th"])
                if cells:
                    cell_text = [c.get_text(strip=True) for c in cells]
                    if len(cell_text) >= 2:
                        data[cell_text[0]] = cell_text[1]

        return data

    # ==================== Utility Methods ====================

    def get_cookies(self) -> Dict[str, str]:
        """Get current session cookies."""
        return self.session.cookies.get_dict()

    def logout(self) -> None:
        """Logout from the portal."""
        self._make_request("/Login/SignOut")
        self._authenticated = False
        self.session = requests.Session()

    def is_authenticated(self) -> bool:
        """Check if client is authenticated."""
        return self._authenticated


class AuthenticationError(Exception):
    """Raised when authentication fails."""
    pass