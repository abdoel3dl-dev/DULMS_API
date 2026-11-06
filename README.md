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

## Adaptive Monitor (GitHub Actions)

`monitor/` checks DULMS every 30 minutes, writes adaptive alerts and twice-daily
digests to the Actions log (WhatsApp is optional), and mirrors academic events to
Google Calendar. Most scheduled runs exit in seconds through a `next_check_at` gate;
a full portal check happens at least every two hours, and more often as deadlines
approach.

What it reports:

- New or updated quizzes, assignments and exams
- Escalating reminders for unsubmitted work (see policy below)
- Live quiz alerts when a window opens and one-time missed-deadline warnings
- New absences per course plus the official absence-warning counter
- New notifications and messages
- Newly published grades
- A summary of pending work and absence ratios in the 07:00/19:00 digests

Alert policy (Cairo time, per item; stops automatically once DULMS shows a submission):

| Situation | Cadence |
| --- | --- |
| Assignment more than 48h away | digest mentions only |
| 48h / 24h / 12h / 6h zones | every 6h / 3h / 2h / 1h |
| Final 2 hours | every 30 minutes |
| Quiz day (before start) | every 3 hours |
| Final hour before a quiz | every 30 minutes |
| Quiz window open | immediate alert, then quiet |
| Quiet hours 23:00-06:30 | non-critical alerts deferred to 06:30 |

Google Calendar receives one event per assignment deadline, quiz window and exam plus
a full set of short reminder events that mirror the escalation above: twice-daily
07:00/19:00 digests for pending work, 6h/3h/2h/1h/30m assignment reminders, and
3-hourly/30-minute quiz-day reminders. Reminder events are transparent, patched in
place, and removed automatically once DULMS reports a submission. The main event keeps
a single popup as a fallback. Submitted work becomes a green `Done:` event with no
reminders and missed work a red `MISSED:` event.

### 1. WhatsApp setup (CallMeBot, free)

1. Save `+34 644 51 95 23` to your contacts.
2. Send it this exact WhatsApp message: `I allow callmebot to send me messages`
3. The bot replies with your API key.
4. Add the repository secrets:

```bash
gh secret set DULMS_USERNAME
gh secret set DULMS_PASSWORD
gh secret set WHATSAPP_PHONE        # e.g. 201012345678
gh secret set CALLMEBOT_APIKEY
```

Twilio and Meta WhatsApp Cloud API are also supported through `monitor/notify.py`
(`WHATSAPP_PROVIDER=twilio|meta`); configure their secrets from `.env.example`.

### 2. Google Calendar setup

1. In the Google Cloud project that owns your OAuth client, enable **Google Calendar API**.
2. Add `http://localhost:8765/` to the OAuth client's **Authorized redirect URIs**.
3. Set the OAuth consent screen publishing status to **In production** so the refresh
   token does not expire after 7 days (Testing mode limitation).
4. Run the helper locally and authorize once:

```bash
pip install -r requirements.txt
python scripts/google_auth.py --client-secrets /path/to/client_secret_*.json
```

5. Store the printed values:

```bash
gh secret set GOOGLE_CLIENT_ID
gh secret set GOOGLE_CLIENT_SECRET
gh secret set GOOGLE_REFRESH_TOKEN
```

Optionally set the target calendar with a repository variable
`GOOGLE_CALENDAR_ID` (default: `primary`).

If the logs show `invalid_grant: Token has been expired or revoked`, the refresh token
has lapsed. This happens after 7 days while the OAuth consent screen is in **Testing**;
publish it to **In production**, then re-run the helper and update
`GOOGLE_REFRESH_TOKEN`.

### 3. Schedule and operations

`.github/workflows/monitor.yml` runs every 30 minutes. The first step reads
`next_check_at` from the state branch and skips the job when nothing is due, so
dependencies and the portal login only run when needed. Digests go out at 07:00 and
19:00 Cairo; adaptive alerts follow the policy above.

Runtime data lives on the orphan `monitor-state` branch (`state/state.json` and
`reports/latest.md`) instead of `main`, keeping the code history clean. The workflow
checks it out into `_state`, then commits updates back with `[skip ci]`.

Manual run:

```bash
gh workflow run monitor.yml -f dry_run=true    # preview without sending/saving
gh workflow run monitor.yml -f force=true      # ignore the gate and run now
gh workflow run monitor.yml -f init_state=true # re-baseline without alert spam
```

Local preview:

```bash
set -a; source .env; set +a
CALENDAR_ENABLED=false WHATSAPP_PROVIDER=console python -m monitor.main --dry-run --console
python -m pytest -q
```

Runtime is typically 1-2 minutes per run, well inside the GitHub Actions free tier.
Credentials live only in GitHub Actions secrets and are never written to the repo.

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.
1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

## Disclaimer

This is an **unofficial** SDK and is not affiliated with, endorsed, or supported by Delta University. Use this software responsibly and only with your own credentials. The maintainers are not responsible for any misuse of this SDK.
