"""Handlerlar uchun umumiy vositalar: ORM chaqiruvi, til middleware'i, tugma matni filtri."""

import html
import logging
from collections.abc import Awaitable, Callable
from functools import cache, partial
from typing import Any

from aiogram import BaseMiddleware
from aiogram.filters import Filter
from aiogram.types import Message, TelegramObject, User
from asgiref.sync import sync_to_async
from django.conf import settings
from django.db import close_old_connections, connection
from django.utils import translation
from django.utils.translation import gettext as _

from . import services

logger = logging.getLogger("bot")


async def drop_markup(message) -> None:
    """Inline tugmalarni olib tashlash (ikki marta bosilmasligi uchun). Xato muhim emas."""
    if message is None:
        return
    try:
        await message.edit_reply_markup(reply_markup=None)
    except Exception as exc:  # noqa: BLE001
        logger.debug("Tugmalar olib tashlanmadi: %s", exc)


def esc(value) -> str:
    return html.escape(str(value or ""))


def _close_old_connections():
    # Uzoq ishlaydigan jarayonda uzilgan yoki eskirgan DB ulanishlarini yopamiz (Django so'rov sikli yo'q).
    # Ochiq tranzaksiya ichida (masalan, testlarda) ulanishga tegilmaydi.
    if not connection.in_atomic_block:
        close_old_connections()


def _with_fresh_connection(func, *args, **kwargs):
    _close_old_connections()
    try:
        return func(*args, **kwargs)
    finally:
        _close_old_connections()


async def db(func, *args, **kwargs):
    """Sinxron ORM funksiyasini asinxron handlerdan chaqirish (faol til konteksti saqlanadi)."""
    return await sync_to_async(partial(_with_fresh_connection, func, *args, **kwargs), thread_sensitive=True)()


@cache
def translations_of(msgid: str) -> frozenset:
    """Bir matnning barcha tillardagi tarjimalari (tugma bosilganini aniqlash uchun)."""
    values = set()
    for code, _name in settings.LANGUAGES:
        with translation.override(code):
            values.add(_(msgid))
    values.add(msgid)
    return frozenset(values)


class TextIs(Filter):
    """Xabar matni berilgan tugmalardan biriga (istalgan tilda) teng bo'lsa."""

    def __init__(self, *msgids: str):
        self.msgids = msgids

    async def __call__(self, message: Message) -> bool:
        text = (message.text or "").strip()
        return bool(text) and any(text in translations_of(m) for m in self.msgids)


class LanguageMiddleware(BaseMiddleware):
    """Har bir yangilanish uchun foydalanuvchi tilini aniqlaydi va `translation.override` o'rnatadi.

    data["lang"] — faol til, data["lang_known"] — foydalanuvchi tilni tanlaganmi.
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user: User | None = data.get("event_from_user")
        lang = None
        if user is not None:
            try:
                lang = await db(services.get_language, user.id)
            except Exception:  # noqa: BLE001 — til aniqlanmasa ham bot ishlashda davom etadi
                logger.exception("Til aniqlanmadi")
        data["lang_known"] = lang is not None
        data["lang"] = lang or services.normalize_language(user.language_code if user else None)
        with translation.override(data["lang"]):
            return await handler(event, data)
