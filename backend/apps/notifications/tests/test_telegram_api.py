"""Telegram API yordamchilari: HTML'ni buzmasdan qisqartirish va 400 xatolarini qayta ishlash."""

import io
import json
import urllib.error

import pytest

from apps.notifications import telegram
from apps.notifications.telegram import MESSAGE_LIMIT, tg_len, truncate_html


def test_truncate_html_never_cuts_tags_or_entities():
    text = "<b>Sarlavha</b>\n" + "a &amp; <code>b</code> " * 1000
    for limit in (50, 51, 52, 53, 100, 4000):
        result = truncate_html(text, limit=limit)
        assert tg_len(result) <= limit
        assert result.count("<b>") == result.count("</b>")
        assert result.count("<code>") == result.count("</code>")
        # entity o'rtasidan kesilmagan
        assert not result.rstrip("…</code>b").endswith("&am")
    short = "<b>ok</b>"
    assert truncate_html(short) == short


def test_truncate_html_counts_emoji_as_two_units():
    text = "😀" * 3000
    result = truncate_html(text)
    assert tg_len(result) <= 4000


def _http_error(code, description):
    body = json.dumps({"ok": False, "error_code": code, "description": description}).encode()
    return urllib.error.HTTPError("https://api.telegram.org", code, "err", {}, io.BytesIO(body))


def test_send_message_retries_plain_text_on_400(monkeypatch, settings, caplog):
    settings.TELEGRAM_BOT_TOKEN = "x"
    payloads = []

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(request, timeout=0):
        payload = json.loads(request.data.decode())
        payloads.append(payload)
        if len(payloads) == 1:
            raise _http_error(400, "Bad Request: can't parse entities: unclosed tag")
        return Response(json.dumps({"ok": True}).encode())

    monkeypatch.setattr(telegram.urllib.request, "urlopen", fake_urlopen)
    with caplog.at_level("ERROR"):
        body = telegram.send_message(1, "<b>salom &amp; " + "x" * 5000)
    assert body["ok"]
    assert tg_len(payloads[0]["text"]) <= MESSAGE_LIMIT
    assert "parse_mode" not in payloads[1] and payloads[1]["text"].startswith("salom & ")
    assert any("Telegram 400" in r.message for r in caplog.records)


def test_send_message_403_not_retried(monkeypatch, settings):
    settings.TELEGRAM_BOT_TOKEN = "x"
    calls = []

    def fake_urlopen(request, timeout=0):
        calls.append(1)
        raise _http_error(403, "Forbidden: bot was blocked by the user")

    monkeypatch.setattr(telegram.urllib.request, "urlopen", fake_urlopen)
    assert telegram.send_message(1, "hi")["ok"] is False
    assert len(calls) == 1


def test_send_message_5xx_raises_for_retry(monkeypatch, settings):
    settings.TELEGRAM_BOT_TOKEN = "x"

    def fake_urlopen(request, timeout=0):
        raise _http_error(502, "Bad Gateway")

    monkeypatch.setattr(telegram.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(telegram.TelegramError):
        telegram.send_message(1, "hi")
