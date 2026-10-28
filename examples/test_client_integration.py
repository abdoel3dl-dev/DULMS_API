import sys
import os
import json

# Add parent directory of dulms_api_client to sys.path to allow importing dulms_api_client package
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(parent_dir)

from dulms_api_client import DULMSClient

def run_test():
    client = DULMSClient()
    student_id = os.environ.get("DULMS_USERNAME", "YOUR_STUDENT_ID")
    password = os.environ.get("DULMS_PASSWORD", "YOUR_PASSWORD")
    
    if student_id == "YOUR_STUDENT_ID":
        print("Please set DULMS_USERNAME and DULMS_PASSWORD environment variables.")
        return

    print("Attempting to login...")
    try:
        client.login(student_id, password)
        print("Authentication successful:", client.is_authenticated())
    except Exception as e:
        print(f"Login failed: {e}")
        return

    try:
        print("\n[Profile]")
        profile = client.get_profile()
        print("  Profile object:", profile)
        print("  Student Name:", profile.student_name)
        print("  Faculty:", profile.faculty)
        print("  Level:", profile.level)
        print("  GPA:", profile.general_grade)
    except Exception as e:
        print("  Failed to fetch profile:", e)

    try:
        print("\n[Current Semester]")
        semester = client.get_current_semester()
        print("  Current Semester:", semester)
    except Exception as e:
        print("  Failed to fetch current semester:", e)

    try:
        print("\n[Absence Warnings]")
        warnings = client.get_absence_warnings()
        print("  Warnings count:", warnings)
    except Exception as e:
        print("  Failed to fetch absence warnings:", e)

    try:
        print("\n[Grades]")
        grades = client.get_grades()
        print("  Grades object:", grades)
        if grades.grades_data:
            print("  First row header/data:", grades.grades_data[:2])
    except Exception as e:
        print("  Failed to fetch grades:", e)

    try:
        print("\n[Final Results]")
        final_results = client.get_final_results()
        print("  Final Results object:", final_results)
        if final_results.grades_data:
            print("  First row header/data:", final_results.grades_data[:2])
    except Exception as e:
        print("  Failed to fetch final results:", e)

    try:
        print("\n[Schedule]")
        schedule = client.get_schedule()
        print("  Schedule object:", schedule)
        if schedule.schedule_data:
            print("  First row header/data:", schedule.schedule_data[:2])
    except Exception as e:
        print("  Failed to fetch schedule:", e)

    try:
        print("\n[Exam Schedule]")
        exam_schedule = client.get_exam_schedule()
        print("  Exam Schedule object:", exam_schedule)
        if exam_schedule.schedule_data:
            print("  First row header/data:", exam_schedule.schedule_data[:2])
    except Exception as e:
        print("  Failed to fetch exam schedule:", e)

    try:
        print("\n[Attendance]")
        attendance = client.get_attendance()
        print("  Attendance object:", attendance)
        if attendance.attendance_data:
            print("  First row header/data:", attendance.attendance_data[:2])
    except Exception as e:
        print("  Failed to fetch attendance:", e)

    try:
        print("\n[Messages]")
        messages = client.get_messages()
        print(f"  Latest Messages ({len(messages)}):")
        for msg in messages[:2]:
            print("    -", msg)
    except Exception as e:
        print("  Failed to fetch messages:", e)

    try:
        print("\n[Notifications]")
        notifications = client.get_notifications()
        print(f"  Latest Notifications ({len(notifications)}):")
        for notif in notifications[:2]:
            print("    -", notif)
    except Exception as e:
        print("  Failed to fetch notifications:", e)

    try:
        print("\n[Assignments]")
        assignments = client.get_assignments()
        print(f"  Assignments ({len(assignments)}):")
        for assign in assignments[:2]:
            print("    -", assign)
    except Exception as e:
        print("  Failed to fetch assignments:", e)

    try:
        print("\n[Quizzes]")
        quizzes = client.get_quizzes()
        print(f"  Quizzes ({len(quizzes)}):")
        for quiz in quizzes[:2]:
            print("    -", quiz)
    except Exception as e:
        print("  Failed to fetch quizzes:", e)

    try:
        print("\n[Course History]")
        history = client.get_course_history()
        print("  Course History object:", history)
        if history.grades_data:
            print("  First row header/data:", history.grades_data[:2])
    except Exception as e:
        print("  Failed to fetch course history:", e)

    try:
        print("\n[Program Chart]")
        chart = client.get_program_chart()
        print("  Program Chart object:", chart)
        if chart.schedule_data:
            print("  First row header/data:", chart.schedule_data[:2])
    except Exception as e:
        print("  Failed to fetch program chart:", e)

    try:
        print("\n[Financial Statement]")
        financial = client.get_financial_statement()
        print("  Financial keys:", list(financial.keys())[:10])
    except Exception as e:
        print("  Failed to fetch financial statement:", e)

    try:
        print("\n[Student Balances]")
        balances = client.get_student_balances()
        print("  Balances keys/values:", list(balances.items())[:10])
    except Exception as e:
        print("  Failed to fetch student balances:", e)

    print("\n[Logout]")
    client.logout()
    print("  Authenticated after logout:", client.is_authenticated())

if __name__ == "__main__":
    run_test()
