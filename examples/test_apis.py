#!/usr/bin/env python3
import requests
import os
from bs4 import BeautifulSoup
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

# Test important endpoints discovered
endpoints = [
    '/Messages/GetStudentLatestMessages',
    '/Notifications/GetStudentLatestNotifications',
    '/Profile/GetStudentsAbsenceWarningsNumber',
    '/Profile/Gettime',
    '/Questions/GetQuestionsTypes',
]

for ep in endpoints:
    try:
        r = session.get(f'{BASE_URL}{ep}')
        print(f'{ep}: {r.status_code}')
        if r.status_code == 200:
            try:
                data = r.json()
                print(f'  JSON: {json.dumps(data, indent=2, default=str)[:1000]}')
            except:
                print(f'  Text: {r.text[:500]}')
    except Exception as e:
        print(f'{ep}: ERROR - {e}')
    print('---')