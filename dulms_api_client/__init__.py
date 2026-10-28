"""
Delta University Learning Management System (DULMS) API Client

A comprehensive Python API client for accessing Delta University's DULMS portal.
Supports authentication, profile data, grades, attendance, schedule, messages, and more.

Installation:
    pip install requests beautifulsoup4

Usage:
    from dulms_api_client import DULMSClient

    client = DULMSClient()
    client.login("YOUR_STUDENT_ID", "YOUR_PASSWORD")

    profile = client.get_profile()
    grades = client.get_grades()
    schedule = client.get_schedule()
"""

from .client import DULMSClient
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

__version__ = "1.0.0"
__author__ = "Delta University Student API Client"

__all__ = [
    "DULMSClient",
    "StudentProfile",
    "StudentGrades",
    "StudentSchedule",
    "StudentAttendance",
    "StudentMessages",
    "StudentNotifications",
    "StudentAssignments",
    "StudentQuizzes",
]