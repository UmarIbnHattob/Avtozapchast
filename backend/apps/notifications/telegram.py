"""Telegram Bot API orqali xabar yuborish (Django tomonidan; bot jarayonidan mustaqil)."""

import json
import logging
import urllib.error
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)
API_URL = "https://api.telegram.org/bot{token}/{method}"


class TelegramError(Exception):
    pass


def call(method: str, payload: dict, timeout: int = 15) -> dict:
    token = settings.TELEGRAM_BOT_TOKEN
    if not token:
        logger.info("Telegram token yo'q, xabar yuborilmadi: %s %s", method, payload.get("chat_id"))
        return {}
    data = json.dumps(payload).encode()
    request = urllib.request.Request(
        API_URL.format(token=token, method=method), data=data, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        body = json.loads(exc.read().decode() or "{}")
        # 403 — foydalanuvchi botni bloklagan; qayta urinish foydasiz
        if exc.code in (400, 403):
            logger.warning("Telegram %s: %s", exc.code, body.get("description"))
            return body
        raise TelegramError(str(body)) from exc
    except urllib.error.URLError as exc:
        raise TelegramError(str(exc)) from exc
    return body


def send_message(chat_id: int, text: str, buttons: list | None = None) -> dict:
    """`buttons` — qatorlar ro'yxati: [[{"text": "...", "url": "..."} yoki {"text", "callback_data"}]]."""
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": buttons}
    return call("sendMessage", payload)
