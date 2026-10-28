"""WhatsApp delivery backends."""

from __future__ import annotations

import logging
import re
from abc import ABC, abstractmethod
from typing import List

import requests

from .config import Settings

LOGGER = logging.getLogger(__name__)


class NotificationError(RuntimeError):
    pass


def _chunks(text: str, limit: int) -> List[str]:
    """Split text on line boundaries while respecting the provider limit."""
    if len(text) <= limit:
        return [text]
    chunks: List[str] = []
    current: List[str] = []
    size = 0
    for line in text.splitlines(keepends=True):
        if size + len(line) > limit and current:
            chunks.append("".join(current).rstrip() + "\n")
            current = []
            size = 0
        while len(line) > limit:
            chunks.append(line[:limit])
            line = line[limit:]
        current.append(line)
        size += len(line)
    if current:
        chunks.append("".join(current).rstrip() + "\n")
    return chunks


class Notifier(ABC):
    limit = 3500

    @abstractmethod
    def _send_one(self, text: str) -> None:
        ...

    def send(self, text: str) -> int:
        chunks = _chunks(text, self.limit)
        for index, chunk in enumerate(chunks, start=1):
            LOGGER.info("Sending report part %s/%s (%s chars)", index, len(chunks), len(chunk))
            self._send_one(chunk)
        return len(chunks)


class ConsoleNotifier(Notifier):
    def _send_one(self, text: str) -> None:
        print("----- WHATSAPP MESSAGE -----")
        print(text)
        print("----- END MESSAGE -----")


class CallMeBotNotifier(Notifier):
    """Free personal WhatsApp gateway (https://www.callmebot.com/blog/free-api-whatsapp-messages/)."""

    ENDPOINT = "https://api.callmebot.com/whatsapp.php"
    limit = 900

    def __init__(self, phone: str, apikey: str):
        self.phone = phone
        self.apikey = apikey

    def _send_one(self, text: str) -> None:
        try:
            response = requests.get(
                self.ENDPOINT,
                params={"phone": self.phone, "text": text, "apikey": self.apikey},
                timeout=30,
            )
        except requests.RequestException as exc:
            raise NotificationError(f"CallMeBot request failed: {exc}") from exc
        body = response.text.strip()
        if response.status_code != 200 or re.search(r"\b(error|invalid|not allowed|expired)\b", body, re.I):
            raise NotificationError(f"CallMeBot rejected the message: {body[:300]}")


class TwilioNotifier(Notifier):
    limit = 1500

    def __init__(self, account_sid: str, auth_token: str, sender: str, recipient: str):
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.sender = sender if sender.startswith("whatsapp:") else f"whatsapp:{sender}"
        self.recipient = recipient if recipient.startswith("whatsapp:") else f"whatsapp:{recipient}"

    def _send_one(self, text: str) -> None:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
        try:
            response = requests.post(
                url,
                data={"From": self.sender, "To": self.recipient, "Body": text},
                auth=(self.account_sid, self.auth_token),
                timeout=30,
            )
        except requests.RequestException as exc:
            raise NotificationError(f"Twilio request failed: {exc}") from exc
        if response.status_code >= 300:
            raise NotificationError(f"Twilio rejected the message: {response.text[:300]}")


class MetaWhatsAppNotifier(Notifier):
    limit = 3500

    def __init__(self, access_token: str, phone_number_id: str, recipient: str):
        self.access_token = access_token
        self.phone_number_id = phone_number_id
        self.recipient = recipient

    def _send_one(self, text: str) -> None:
        url = f"https://graph.facebook.com/v21.0/{self.phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": self.recipient,
            "type": "text",
            "text": {"body": text, "preview_url": False},
        }
        try:
            response = requests.post(
                url,
                json=payload,
                headers={"Authorization": f"Bearer {self.access_token}"},
                timeout=30,
            )
        except requests.RequestException as exc:
            raise NotificationError(f"Meta WhatsApp request failed: {exc}") from exc
        if response.status_code >= 300:
            raise NotificationError(f"Meta WhatsApp rejected the message: {response.text[:300]}")


def build_notifier(settings: Settings) -> Notifier:
    provider = settings.whatsapp_provider
    if provider == "callmebot":
        assert settings.whatsapp_phone and settings.callmebot_apikey
        return CallMeBotNotifier(settings.whatsapp_phone, settings.callmebot_apikey)
    if provider == "twilio":
        assert settings.twilio_account_sid and settings.twilio_auth_token
        assert settings.twilio_from and settings.whatsapp_phone
        return TwilioNotifier(
            settings.twilio_account_sid,
            settings.twilio_auth_token,
            settings.twilio_from,
            settings.whatsapp_phone,
        )
    if provider == "meta":
        assert settings.meta_access_token and settings.meta_phone_number_id
        assert settings.whatsapp_phone
        return MetaWhatsAppNotifier(
            settings.meta_access_token,
            settings.meta_phone_number_id,
            settings.whatsapp_phone,
        )
    return ConsoleNotifier()
