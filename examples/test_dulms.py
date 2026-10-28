#!/usr/bin/env python3
"""Script to explore DULMS portal and discover all available API endpoints"""

import requests
import os
from bs4 import BeautifulSoup
import re

BASE_URL = "https://dulms.deltauniv.edu.eg"

def login_and_explore(username, password):
    """Login and explore available endpoints"""
    session = requests.Session()

    # Get login page for VIEWSTATE
    login_page = session.get(f"{BASE_URL}/Login.aspx")
    soup = BeautifulSoup(login_page.text, "html.parser")

    viewstate = soup.find('input', {'id': '__VIEWSTATE'})
    viewstategenerator = soup.find('input', {'id': '__VIEWSTATEGENERATOR'})
    eventvalidation = soup.find('input', {'id': '__EVENTVALIDATION'})

    data = {
        "__VIEWSTATE": viewstate['value'] if viewstate else '',
        "__VIEWSTATEGENERATOR": viewstategenerator['value'] if viewstategenerator else '',
        "__EVENTVALIDATION": eventvalidation['value'] if eventvalidation else '',
        "txtname": username,
        "Type": "1",
        "txtPass": password,
        "Button1": "Login"
    }

    # Login
    login_resp = session.post(f"{BASE_URL}/Login.aspx", data=data, allow_redirects=True)

    print(f"Login status: {login_resp.status_code}")
    print(f"Session cookies: {session.cookies.get_dict()}")

    # Try to access profile page
    profile_resp = session.get(f"{BASE_URL}/Profile/StudentProfile")
    print(f"\nProfile page status: {profile_resp.status_code}")

    # Extract all links from profile page
    soup = BeautifulSoup(profile_resp.text, "html.parser")

    # Find AJAX endpoints by looking for __doPostBack calls
    ajax_pattern = r"WebForm_DoPostBack\('([^']+)'"
    ajax_calls = re.findall(ajax_pattern, profile_resp.text)
    print(f"\nAJAX postback calls found: {set(ajax_calls)}")

    # Find all form actions and links
    for link in soup.find_all('a', href=True):
        href = link['href']
        print(f"Link: {href}")

    # Try API endpoints
    api_endpoints = [
        "/Profile/GetStudentAcademicData",
        "/Profile/GetStudentProfile",
        "/Assignment/GetStudentAssignments",
        "/Quizzes/GetStudentQuizzes",
        "/Grades/GetStudentGrades",
        "/Attendance/GetStudentAttendance",
        "/Schedule/GetStudentSchedule",
        "/Messages/GetStudentMessages"
    ]

    print("\n--- Testing API Endpoints ---")
    for endpoint in api_endpoints:
        try:
            resp = session.get(f"{BASE_URL}{endpoint}")
            print(f"{endpoint}: {resp.status_code}")
            if resp.status_code == 200:
                try:
                    print(f"  -> JSON: {resp.json()}")
                except:
                    print(f"  -> Response length: {len(resp.text)}")
        except Exception as e:
            print(f"{endpoint}: Error - {e}")

    return session

if __name__ == "__main__":
    # Test with provided credentials
    username = os.getenv("DULMS_USERNAME", "YOUR_STUDENT_ID")
    password = os.getenv("DULMS_PASSWORD", "YOUR_PASSWORD")

    if username == "YOUR_STUDENT_ID":
        print("Please set DULMS_USERNAME and DULMS_PASSWORD environment variables.")
        exit(1)

    try:
        session = login_and_explore(username, password)
    except Exception as e:
        print(f"Error: {e}")