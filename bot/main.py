"""Botni ishga tushirish: `python -m bot.main` (repozitoriy ildizidan yoki Docker'da).

    python -m bot.main          # long polling
    python -m bot.main --check  # sozlama, baza va handlerlarni tekshirish (Telegram'ga ulanmaydi)
"""

import argparse
import asyncio
import logging
import sys

logger = logging.getLogger("bot")


async def _make_storage():
    """FSM xotirasi: Redis bo'lsa RedisStorage (qayta ishga tushganda suhbat holati saqlanadi), aks holda xotira."""
    from aiogram.fsm.storage.memory import MemoryStorage
    from django.conf import settings

    redis_url = getattr(settings, "REDIS_URL", "")
    if redis_url:
        try:
            from aiogram.fsm.storage.redis import DefaultKeyBuilder, RedisStorage

            storage = RedisStorage.from_url(
                redis_url,
                key_builder=DefaultKeyBuilder(prefix="zapbot"),
                state_ttl=60 * 60 * 24 * 3,
                data_ttl=60 * 60 * 24 * 3,
            )
            await storage.redis.ping()
            return storage
        except Exception as exc:  # noqa: BLE001
            logger.warning("Redis mavjud emas (%s) — FSM xotirada saqlanadi", exc)
    return MemoryStorage()


def build_dispatcher(storage=None):
    from aiogram import Dispatcher
    from aiogram.fsm.storage.memory import MemoryStorage
    from aiogram.types import ErrorEvent
    from django.utils.translation import gettext as _

    from .handlers import get_routers
    from .utils import LanguageMiddleware

    dp = Dispatcher(storage=storage or MemoryStorage())
    dp.update.outer_middleware(LanguageMiddleware())
    dp.include_routers(*get_routers())

    @dp.errors()
    async def on_error(event: ErrorEvent):
        """Har qanday xato logga yoziladi, foydalanuvchiga muloyim javob; polling to'xtamaydi."""
        logger.exception("Handler xatosi: %s", event.exception, exc_info=event.exception)
        update = event.update
        text = _("Sorry, something went wrong. Please try again a bit later or press /start.")
        try:
            if update.message:
                await update.message.answer(text)
            elif update.callback_query:
                await update.callback_query.answer(text[:190], show_alert=True)
        except Exception:  # noqa: BLE001
            logger.exception("Xato haqida javob yuborilmadi")
        return True

    return dp


async def _set_commands(bot) -> None:
    from aiogram.types import BotCommand
    from django.utils import translation
    from django.utils.translation import gettext as _
    from django.utils.translation import gettext_noop

    commands = [
        ("start", gettext_noop("Main menu")),
        ("request", gettext_noop("Request a part")),
        ("orders", gettext_noop("My requests and orders")),
        ("lang", gettext_noop("Change language")),
        ("cancel", gettext_noop("Cancel")),
    ]
    # Telegram til kodlari: uz, ru, en (+ standart ro'yxat o'zbekcha)
    for tg_lang, lang in ((None, "uz"), ("uz", "uz"), ("ru", "ru"), ("en", "en")):
        with translation.override(lang):
            items = [BotCommand(command=c, description=_(d)) for c, d in commands]
        try:
            await bot.set_my_commands(items, language_code=tg_lang)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Buyruqlar ro'yxati o'rnatilmadi (%s): %s", tg_lang, exc)


async def run_polling(token: str) -> None:
    from aiogram import Bot
    from aiogram.client.default import DefaultBotProperties
    from aiogram.enums import ParseMode

    storage = await _make_storage()
    dp = build_dispatcher(storage)
    bot = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True))
    try:
        me = await bot.get_me()
        logger.info("Bot ishga tushdi: @%s (FSM: %s)", me.username, type(storage).__name__)
        await _set_commands(bot)
        # SIGINT/SIGTERM kelganda polling ohista to'xtaydi (aiogram handle_signals)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types(), handle_signals=True)
    finally:
        await storage.close()
        await bot.session.close()
        logger.info("Bot to'xtadi")


def check() -> int:
    """Telegram'ga ulanmasdan tekshiruv: Django, baza, handlerlar."""
    from django.conf import settings
    from django.db import connection

    build_dispatcher()
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    print("OK: Django sozlandi, baza ulandi, handlerlar yuklandi.")
    if not settings.TELEGRAM_BOT_TOKEN:
        print("DIQQAT: TELEGRAM_BOT_TOKEN bo'sh — bot ishga tushmaydi.")
        return 1
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m bot.main", description="autozapchast.uz Telegram boti")
    parser.add_argument("--check", action="store_true", help="sozlamalarni tekshirish va chiqish")
    args = parser.parse_args(argv)

    from .django_setup import setup

    setup()
    from django.conf import settings

    if args.check:
        return check()
    token = settings.TELEGRAM_BOT_TOKEN
    if not token:
        print(
            "TELEGRAM_BOT_TOKEN bo'sh. BotFather'dan token oling va .env fayliga yozing: TELEGRAM_BOT_TOKEN=...",
            file=sys.stderr,
        )
        return 2
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)
    try:
        asyncio.run(run_polling(token))
    except (KeyboardInterrupt, SystemExit):
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
