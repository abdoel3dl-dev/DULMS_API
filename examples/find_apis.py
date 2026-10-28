#!/usr/bin/env python3
import requests
import os
from bs4 import BeautifulSoup
import re
import json

BASE_URL = 'https://dulms.deltauniv.edu.eg'
session = requests.Session()

# Login
login_page = session.get(f'{BASE_URL}/Login.aspx')
soup = BeautifulSoup(login_page.text, 'html.parser')

data = {
    '__VIEWSTATE': soup.find('input', {'id': '__VIEWSTATE'})['value'],
    '__VIEWSTATEGENERATOR': soup.find('input', {'id': '__VIEWSTATEGENERATOR'})['value'],
    '__EVENTVALIDATION': soup.find('input', {'id': '__EVENTVALIDATION'})['value'],
    'txtname': os.getenv('DULMS_USERNAME', 'YOUR_STUDENT_ID'),
    'Type': '1',
    'txtPass': os.getenv('DULMS_PASSWORD', 'YOUR_PASSWORD'),
    'Button1': 'Login'
}
session.post(f'{BASE_URL}/Login.aspx', data=data)

# Get profile page and find all JS
r = session.get(f'{BASE_URL}/Profile/StudentProfile')
soup = BeautifulSoup(r.text, 'html.parser')

# Find all script tags
scripts = soup.find_all('script')
print(f'Found {len(scripts)} script tags')

# Look for API URLs in scripts
all_js = r.text

# Simple pattern to find URLs
url_pattern = r'["\'](/[^"\']+)["\']'
urls = re.findall(url_pattern, all_js)
print(f'\nURLs found in JS:')
unique_urls = sorted(set(url for url in urls if len(url) > 5))
for u in unique_urls[:50]:
    print(f'  {u}')

# Try specific API endpoints discovered
print('\n=== Testing potential API endpoints ===')
potential_apis = [
    '/GradeBook/StudentGradeBook/GetData',
    '/GradeBook/StudentGradeBook/LoadData',
    '/GradeBook/StudentGradeBook/GetGrades',
    '/FinalResult/Results/GetData',
    '/FinalResult/Results/GetResults',
    '/StudentExamSchedual/examsschedule/GetData',
    '/StudentExamSchedual/examsschedule/GetSchedule',
    '/SemesterWorks/absence/GetData',
    '/SemesterWorks/absence/GetAbsence',
    '/StudentSchedual/Schedual/GetData',
    '/StudentSchedual/Schedual/GetSchedule',
    '/Financial/StudentStatement/GetData',
    '/Financial/StudentBalances/GetData',
    '/Messages/Message/GetMessages',
    '/Messages/Message/GetUnread',
    '/Quizzes/StudentQuizzes/GetData',
    '/Assignment/AssignmentStudentList/GetData',
    '/Discussion/StudentDiscussionList/GetData',
]

for api in potential_apis:
    try:
        r = session.get(f'{BASE_URL}{api}')
        if r.status_code == 200 and r.text.strip():
            try:
                data = r.json()
                if data:
                    print(f'{api}: {len(json.dumps(data))} chars JSON')
                    print(f'  Sample: {json.dumps(data, indent=2, default=str)[:500]}')
            except:
                pass
    except Exception as e:
        pass