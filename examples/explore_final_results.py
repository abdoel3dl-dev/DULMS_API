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

# Get final results page
print('=== Final Results ===')
r = session.get(f'{BASE_URL}/FinalResult/Results')
soup = BeautifulSoup(r.text, 'html.parser')
print(r.text[:5000])

print('\n\n=== Course History ===')
r = session.get(f'{BASE_URL}/CourseHistory/History')
soup = BeautifulSoup(r.text, 'html.parser')
print(r.text[:5000])

print('\n\n=== Financial Statement ===')
r = session.get(f'{BASE_URL}/Financial/StudentStatement')
soup = BeautifulSoup(r.text, 'html.parser')
print(r.text[:5000])