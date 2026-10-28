from monitor.config import Settings
from monitor.portal import Portal

SETTINGS = Settings(username="1", password="2")


class FakePortal(Portal):
    def __init__(self, payload):
        super().__init__(SETTINGS)
        self.payload = payload

    def get_json(self, endpoint):
        return self.payload


def test_fetch_assignments_normalises_courses():
    payload = [
        {
            "CourseName": "Data Mining",
            "CourseCode": ["CSC213"],
            "Data": [
                {
                    "AssignmentId": 18830,
                    "AssignmentName": "assign. 2",
                    "StartDate": "Oct 25, 2026 at 04:01 PM",
                    "EndDate": "Oct 30, 2026 at 04:01 PM",
                    "Grade": None,
                    "MaximumGrade": 4,
                    "IsLate": 0,
                    "IsEnded": 0,
                }
            ],
        }
    ]
    items = FakePortal(payload).fetch_assignments()
    assert len(items) == 1
    item = items[0]
    assert item.key == "assignment:18830"
    assert item.course_code == "CSC213"
    assert item.label == "CSC213 - assign. 2"
    assert item.end.strftime("%Y-%m-%d %H:%M") == "2026-10-30 16:01"


def test_fetch_quizzes_skips_empty_course_rows():
    payload = [
        {"Quiz_Id": None, "Code": "CSC214", "Name": "Networks"},
        {
            "Quiz_Id": 34379,
            "QuizName": "Quiz_13",
            "Code": "AI216",
            "Name": "ML",
            "StartDate": "Oct 27, 2026 at 10:00 PM",
            "EndDate": "Oct 27, 2026 at 10:05 PM",
            "MaxGrade": 5,
            "Grade": None,
            "IsEnded": 1,
        },
    ]
    items = FakePortal(payload).fetch_quizzes()
    assert len(items) == 1
    assert items[0].max_grade == 5


def test_fetch_absences_counts_states_and_ratios():
    payload = [
        {
            "Code": "CSC214",
            "Name": "Networks",
            "IsAbsent": True,
            "AbsentRatio": "Group: F (Abs: 1 of 5)  #  SubGroup: C5 (Abs: 1 of 6)",
            "LectureDate": "Mon, 05/10/2026",
        },
        {
            "Code": "CSC214",
            "Name": "Networks",
            "IsAbsent": False,
            "AbsentRatio": "Group: F (Abs: 1 of 5)  #  SubGroup: C5 (Abs: 1 of 6)",
            "LectureDate": "Thu, 08/10/2026",
        },
        {
            "Code": "CSC214",
            "Name": "Networks",
            "IsAbsent": None,
            "AbsentRatio": "Group: F (Abs: 1 of 5)",
            "LectureDate": "Mon, 12/10/2026",
        },
    ]
    absences = FakePortal(payload).fetch_absences()
    entry = absences["CSC214"]
    assert entry.absent == 1
    assert entry.attended == 1
    assert entry.unknown == 1
    assert entry.known == 2
    assert entry.ratios == ["1/5", "1/6"]
    assert entry.latest.strftime("%Y-%m-%d") == "2026-10-12"


def test_fetch_exams_flattens_course_data():
    payload = [
        {
            "CourseName": "Networks",
            "Data": [
                {
                    "ExamId": 10,
                    "ExamName": "Final",
                    "ExamDate": "Jan 10, 2027 at 09:00 AM",
                    "StartTime": "09:00",
                    "EndTime": "11:00",
                    "ClassRoomName": "Hall 8",
                }
            ],
        }
    ]
    items = FakePortal(payload).fetch_exams()
    assert len(items) == 1
    assert items[0].title == "Final"
    assert items[0].details["room"] == "Hall 8"
    assert items[0].end.hour == 11
