#!/usr/bin/env python3
import requests
import os
from bs4 import BeautifulSoup
import json
import re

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

def extract_table_data(url, name):
    r = session.get(url)
    soup = BeautifulSoup(r.text, 'html.parser')

    # Find all tables with data
    tables = soup.find_all('table')
    print(f'\n=== {name} ===')
    print(f'Found {len(tables)} tables')

    for table in tables:
        rows = table.find_all('tr')
        if len(rows) > 1:  # Table with data
            data = []
            for row in rows:
                cells = row.find_all(['td', 'th'])
                if cells:
                    row_data = [cell.get_text(strip=True) for cell in cells]
                    data.append(row_data)
            if len(data) > 1:
                print(f'Table with {len(data)} rows:')
                for row in data[:10]:  # First 10 rows
                    print(row)
                return data
    return None

# Extract data from different pages
extract_table_data(f'{BASE_URL}/GradeBook/StudentGradeBook', 'Grade Book')
extract_table_data(f'{BASE_URL}/FinalResult/Results', 'Final Results')
extract_table_data(f'{BASE_URL}/StudentExamSchedual/examsschedule', 'Exam Schedule')
extract_table_data(f'{BASE_URL}/SemesterWorks/absence', 'Absence')
extract_table_data(f'{BASE_URL}/StudentSchedual/Schedual', 'Schedule')
extract_table_data(f'{BASE_URL}/Financial/StudentStatement', 'Financial Statement')
extract_table_data(f'{BASE_URL}/Financial/StudentBalances', 'Student Balances')