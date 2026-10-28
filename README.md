# DULMS API SDK

A comprehensive, unofficial Python API client and SDK for interacting with the Delta University Learning Management System (DULMS) portal.

This SDK allows developers and students to programmatically access their academic data, including profiles, grades, schedules, attendance, messages, assignments, and more.

## Features

- **Authentication**: Secure login using student credentials and ASP.NET viewstate handling.
- **Academic Data**: Retrieve grades, current semester details, final results, and course history.
- **Schedules**: Access weekly class schedules and final exam schedules.
- **Attendance**: Fetch attendance records and absence warnings.
- **Communication**: Read messages and notifications from the portal.
- **Tasks**: View assignments and quizzes.
- **Financials**: Access financial statements and student balances.

## Project Structure

- `dulms_api_client/`: The core SDK package containing the client implementation, data models, and a local REST API server.
- `examples/`: Example scripts showing how to use the SDK to extract data and explore the portal.
- `requirements.txt`: Project dependencies.

## Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/yourusername/dulms-sdk-api.git
   cd dulms-sdk-api
   ```

2. (Optional) Create and activate a virtual environment:
   ```bash
   python -m venv venv
   # On Windows
   venv\Scripts\activate
   # On Linux/Mac
   source venv/bin/activate
   ```

3. Install the required dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Configuration & Security

**Do NOT hardcode your credentials in any script.**

1. Copy the `.env.example` file to a new file named `.env`:
   ```bash
   cp .env.example .env
   ```

2. Open `.env` and configure your credentials:
   ```env
   DULMS_USERNAME="YOUR_STUDENT_ID"
   DULMS_PASSWORD="YOUR_PASSWORD"
   ```
   *Note: The `.env` file is ignored by Git, ensuring your credentials remain safe locally.*

## Usage

Here is a quick example of how to use the SDK:

```python
import os
from dulms_api_client import DULMSClient

def main():
    # Load your credentials
    student_id = os.getenv("DULMS_USERNAME")
    password = os.getenv("DULMS_PASSWORD")

    if not student_id or not password:
        print("Please set your credentials in the environment variables.")
        return

    # Initialize client and login
    client = DULMSClient()
    client.login(student_id, password)

    # Fetch and print profile
    profile = client.get_profile()
    print(f"Name: {profile.student_name}")
    print(f"Faculty: {profile.faculty}")
    print(f"GPA: {profile.general_grade}")

if __name__ == "__main__":
    main()
```

You can find more detailed usage examples in the `examples/` directory.

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.
1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

## Disclaimer

This is an **unofficial** SDK and is not affiliated with, endorsed, or supported by Delta University. Use this software responsibly and only with your own credentials. The maintainers are not responsible for any misuse of this SDK.
