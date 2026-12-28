"""Telegram Bot API orqali xabar yuborish (Django tomonidan; bot jarayonidan mustaqil).

Telegram xabar matni 4096 belgidan oshmasligi kerak — uzun matn HTML teglarini buzmasdan
qisqartiriladi (`truncate_html`). Bot jarayoni ham shu funksiyadan foydalanadi.
"""

import html
import json
import logging
import re
import urllib.error
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)
API_URL = "https://api.telegram.org/bot{token}/{method}"

# Telegram chegarasi (UTF-16 birliklarida). Kichik zaxira qoldiramiz.
MESSAGE_LIMIT = 4096
SAFE_LIMIT = 4000
ELLIPSIS = "…"

# Teg, HTML entity yoki oddiy matn bo'lagi
_TOKEN_RE = re.compile(r"<[^<>]*>|&#?\w+;|[^<&]+|[<&]")
_TAG_RE = re.compile(r"^<\s*(/?)\s*([a-zA-Z][\w-]*)")
_STRIP_TAGS_RE = re.compile(r"<[^<>]*>")


class TelegramError(Exception):
    pass


def tg_len(text: str) -> int:
    """Telegram hisoblaydigan uzunlik (UTF-16 kod birliklari: emoji — 2 ta)."""
    return len(text.encode("utf-16-le")) // 2


def truncate_html(text: str, limit: int = SAFE_LIMIT, suffix: str = ELLIPSIS) -> str:
    """HTML matnni `limit` gacha qisqartiradi: teg yoki `&amp;` o'rtasidan kesilmaydi, ochiq teglar yopiladi.

    Uzunlik xom HTML bo'yicha hisoblanadi (teglar ham) — Telegram faqat ko'rinadigan matnni sanaydi,
    shuning uchun natija albatta chegaraga sig'adi.
    """
    text = text or ""
    if tg_len(text) <= limit:
        return text
    out: list[str] = []
    stack: list[str] = []
    used = 0
    budget = limit - tg_len(suffix)

    def closing(tags) -> str:
        return "".join(f"</{t}>" for t in reversed(tags))

    for token in _TOKEN_RE.findall(text):
        tag = _TAG_RE.match(token) if token.startswith("<") and token.endswith(">") else None
        if tag:
            is_close, name = tag.group(1) == "/", tag.group(2).lower()
            new_stack = list(stack)
            if is_close:
                if name in new_stack:
                    # Eng oxirgi shu nomli tegni yopamiz
                    index = len(new_stack) - 1 - new_stack[::-1].index(name)
                    del new_stack[index]
            elif not token.endswith("/>"):
                new_stack.append(name)
            size = tg_len(token)
            if used + size + tg_len(closing(new_stack)) > budget:
                break
            out.append(token)
            used += size
            stack = new_stack
            continue
        if token.startswith("&") and token.endswith(";") or len(token) == 1:
            size = tg_len(token)
            if used + size + tg_len(closing(stack)) > budget:
                break
            out.append(token)
            used += size
            continue
        # Oddiy matn: belgi-belgi sig'ganicha
        room = budget - used - tg_len(closing(stack))
        if tg_len(token) <= room:
            out.append(token)
            used += tg_len(token)
            continue
        piece = []
        for char in token:
            char_len = tg_len(char)
            if char_len > room:
                break
            piece.append(char)
            room -= char_len
        out.append("".join(piece))
        break
    # Bo'sh teglar qoldirilmasin (masalan, "<b></b>")
    result = "".join(out).rstrip()
    return result + suffix + closing(stack)


def html_to_plain(text: str) -> str:
    """HTML teglarini olib tashlab, entity'larni oddiy belgiga aylantiradi (parse_mode'siz yuborish uchun)."""
    return html.unescape(_STRIP_TAGS_RE.sub("", text or ""))


def truncate_plain(text: str, limit: int = SAFE_LIMIT, suffix: str = ELLIPSIS) -> str:
    text = text or ""
    if tg_len(text) <= limit:
        return text
    budget = limit - tg_len(suffix)
    out, used = [], 0
    for char in text:
        used += tg_len(char)
        if used > budget:
            break
        out.append(char)
    return "".join(out).rstrip() + suffix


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
        try:
            body = json.loads(exc.read().decode() or "{}")
        except ValueError:
            body = {}
        body.setdefault("ok", False)
        body.setdefault("error_code", exc.code)
        if exc.code == 403:
            # Foydalanuvchi botni bloklagan yoki chat yo'q — qayta urinish foydasiz
            logger.warning("Telegram 403 (chat %s): %s", payload.get("chat_id"), body.get("description"))
            return body
        if exc.code == 400:
            # Noto'g'ri so'rov (uzun matn, HTML xatosi, noto'g'ri chat) — qayta urinish foydasiz, lekin bu xato
            logger.error(
                "Telegram 400 (%s, chat %s): %s", method, payload.get("chat_id"), body.get("description")
            )
            return body
        raise TelegramError(str(body)) from exc
    except urllib.error.URLError as exc:
        raise TelegramError(str(exc)) from exc
    return body


def _is_error(body: dict, *needles: str) -> bool:
    if not body or body.get("ok", True):
        return False
    description = str(body.get("description") or "").lower()
    return any(needle in description for needle in needles)


def send_message(chat_id: int, text: str, buttons: list | None = None) -> dict:
    """`buttons` — qatorlar ro'yxati: [[{"text": "...", "url": "..."} yoki {"text", "callback_data"}]].

    Matn 4096 belgiga sig'diriladi. Telegram "message is too long" yoki HTML xatosi qaytarsa —
    oddiy (teglarsiz) qisqartirilgan matn bilan bir marta qayta yuboriladi.
    """
    payload = {
        "chat_id": chat_id,
        "text": truncate_html(text),
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": buttons}
    body = call("sendMessage", payload)
    if _is_error(body, "message is too long", "can't parse entities", "text must be non-empty"):
        retry = dict(payload)
        retry.pop("parse_mode")
        retry["text"] = truncate_plain(html_to_plain(text), limit=3500) or "…"
        body = call("sendMessage", retry)
        if body.get("ok"):
            logger.warning("Telegram xabari qisqartirilgan oddiy matn bilan qayta yuborildi (chat %s)", chat_id)
    return body


def send_photo(chat_id: int, file_id: str, caption: str = "") -> dict:
    """Shu botga yuborilgan rasmni `file_id` bo'yicha boshqa chatga uzatadi."""
    return call("sendPhoto", {"chat_id": chat_id, "photo": file_id, "caption": truncate_plain(caption, limit=1000)})
