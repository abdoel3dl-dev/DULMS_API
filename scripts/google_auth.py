#!/usr/bin/env python3
"""One-time Google OAuth helper that prints a Calendar refresh token.

Prerequisites (Google Cloud Console, project of the provided client secret):
  1. Enable the Google Calendar API.
  2. Add ``http://localhost:8765/`` to the OAuth client's Authorized redirect URIs.
  3. Set the OAuth consent screen publishing status to "In production" so the
     refresh token does not expire after 7 days (Testing mode limitation).
  4. Add your Gmail address as a test user if the app stays in Testing.

Usage:
  python scripts/google_auth.py --client-secrets ~/Downloads/client_secret_....json

The refresh token is printed once; store it as the GOOGLE_REFRESH_TOKEN secret.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]


def load_client_config(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if "web" in data:
        data["web"].setdefault("redirect_uris", [])
        return {"web": data["web"]}
    if "installed" in data:
        return {"installed": data["installed"]}
    raise SystemExit(f"Unsupported client secret file: {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a Google Calendar refresh token")
    parser.add_argument("--client-secrets", type=Path, default=None, help="Path to client_secret_*.json")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="Print the URL instead of opening a browser")
    args = parser.parse_args()

    client_id = os.getenv("GOOGLE_CLIENT_ID")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET")
    if args.client_secrets:
        config = load_client_config(args.client_secrets)
    elif client_id and client_secret:
        config = {
            "web": {
                "client_id": client_id,
                "client_secret": client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        }
    else:
        raise SystemExit("Pass --client-secrets or set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.")

    flow = InstalledAppFlow.from_client_config(config, SCOPES)
    credentials = flow.run_local_server(
        port=args.port,
        open_browser=not args.no_browser,
        authorization_prompt_message="Open this URL to authorize DULMS Monitor: {url}",
        success_message="Authorization complete. You can close this browser tab.",
        prompt="consent",
    )

    print()
    print("Refresh token generated. Add these GitHub secrets:")
    print(f"  GOOGLE_CLIENT_ID={config['web']['client_id']}")
    print("  GOOGLE_CLIENT_SECRET=<the client secret from the JSON file>")
    print(f"  GOOGLE_REFRESH_TOKEN={credentials.refresh_token}")
    print()
    print("Keep the refresh token secret; it grants access to your calendar events.")


if __name__ == "__main__":
    main()
