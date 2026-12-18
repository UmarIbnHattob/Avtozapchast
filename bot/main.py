"""Botni ishga tushirish: `python -m bot.main` (repozitoriy ildizidan yoki Docker'da).

    python -m bot.main          # long polling
    python -m bot.main --check  # sozlama, baza va handlerlarni tekshirish (Telegram'ga ulanmaydi)
    python -m bot.main --health # Docker healthcheck: polling sikli tirikmi (yurak urishi fayli)
"""

import argparse
import asyncio
import logging
import os
import sys
import tempfile
import time

logger = logging.getLogger("bot")

HEARTBEAT_FILE = os.environ.get("BOT_HEARTBEAT_FILE") or os.path.join(tempfile.gettempdir(), "zapbot-heartbeat")
HEARTBEAT_INTERVAL = 30
HEARTBEAT_MAX_AGE = 120


async def _heartbeat() -> None:
    """Polling ishlayotgan paytda faylni muntazam yangilaydi (Docker healthcheck uchun)."""
    while True:
        try:
            with open(HEARTBEAT_FILE, "w") as fh:
                fh.write(str(int(time.time())))
        except OSError as exc:
            logger.warning("Yurak urishi fayli yozilmadi: %s", exc)
        await asyncio.sleep(HEARTBEAT_INTERVAL)


def health() -> int:
    try:
        age = time.time() - os.path.getmtime(HEARTBEAT_FILE)
    except OSError:
        print("Bot ishlamayapti: yurak urishi fayli yo'q", file=sys.stderr)
        return 1
    if age > HEARTBEAT_MAX_AGE:
        print(f"Bot javob bermayapti: oxirgi yurak urishi {int(age)} soniya oldin", file=sys.stderr)
        return 1
    return 0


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


def _events_isolation(storage):
    """Bir foydalanuvchining yangilanishlari ketma-ket ishlanadi (masalan, "Tasdiqlash" ikki marta tez
    bosilsa, ikkinchisi birinchisi tugagach ishlanadi va holat allaqachon tozalangan bo'ladi).
    Redis bo'lsa — Redis qulfi (bir nechta bot jarayoni uchun ham), aks holda jarayon ichidagi qulf."""
    from aiogram.fsm.storage.memory import SimpleEventIsolation

    redis = getattr(storage, "redis", None)
    if redis is not None:
        from aiogram.fsm.storage.redis import RedisEventIsolation

        return RedisEventIsolation(redis=redis, key_builder=storage.key_builder)
    return SimpleEventIsolation()


def build_dispatcher(storage=None):
    from aiogram import Dispatcher
    from aiogram.fsm.storage.memory import MemoryStorage
    from aiogram.types import ErrorEvent
    from django.utils.translation import gettext as _

    from .handlers import get_routers
    from .utils import LanguageMiddleware

    storage = storage or MemoryStorage()
    dp = Dispatcher(storage=storage, events_isolation=_events_isolation(storage))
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

    from .keyboards import MENU_OPEN_APP, mini_app_url

    commands = [
        ("start", gettext_noop("Main menu")),
        ("request", gettext_noop("Request a part")),
        ("orders", gettext_noop("My requests and orders")),
        ("lang", gettext_noop("Change language")),
        ("cancel", gettext_noop("Cancel")),
    ]
    if mini_app_url():
        commands.insert(1, ("app", MENU_OPEN_APP))
    # Telegram til kodlari: uz, ru, en (+ standart ro'yxat o'zbekcha)
    for tg_lang, lang in ((None, "uz"), ("uz", "uz"), ("ru", "ru"), ("en", "en")):
        with translation.override(lang):
            items = [BotCommand(command=c, description=_(d)) for c, d in commands]
        try:
            await bot.set_my_commands(items, language_code=tg_lang)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Buyruqlar ro'yxati o'rnatilmadi (%s): %s", tg_lang, exc)


async def _set_menu_button(bot) -> None:
    """Bot menyusi tugmasi (chat yonida) Mini App'ni ochadi — `MINI_APP_URL` HTTPS bo'lsa.
    Barcha foydalanuvchilar uchun standart tugma (asosiy tilda); har bir chat uchun /start da foydalanuvchi tilida."""
    from aiogram.types import MenuButtonDefault
    from django.conf import settings
    from django.utils import translation

    from .keyboards import menu_button

    with translation.override(settings.LANGUAGE_CODE):
        button = menu_button()
    try:
        # Sozlanmagan bo'lsa — oddiy buyruqlar menyusi (avval o'rnatilgan Mini App tugmasi olib tashlanadi)
        await bot.set_chat_menu_button(menu_button=button or MenuButtonDefault())
        if button is not None:
            logger.info("Mini App menyu tugmasi: %s", button.web_app.url)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Menyu tugmasi o'rnatilmadi: %s", exc)


def _check_username(actual: str | None) -> bool:
    """Saytdagi "Telegram orqali kirish" havolasi TELEGRAM_BOT_USERNAME ga olib boradi.
    U tokendagi botdan farq qilsa, mijoz boshqa botga tushadi va kirish ishlamaydi — buni aniq yozamiz."""
    from django.conf import settings

    configured = (settings.TELEGRAM_BOT_USERNAME or "").lstrip("@").strip()
    if not configured:
        logger.error(
            "TELEGRAM_BOT_USERNAME bo'sh: saytda Telegram orqali kirish tugmasi ko'rinmaydi. "
            ".env ga TELEGRAM_BOT_USERNAME=%s yozing va `docker compose up -d` qiling.", actual,
        )
        return False
    if actual and configured.lower() != actual.lower():
        logger.error(
            "TELEGRAM_BOT_USERNAME=%s, lekin token @%s botiga tegishli: saytdagi kirish havolasi boshqa botga "
            "olib boradi. .env da TELEGRAM_BOT_USERNAME=%s qiling va `docker compose up -d` qiling.",
            configured, actual, actual,
        )
        return False
    return True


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
        _check_username(me.username)
        # Avval webhook o'rnatilgan bo'lsa getUpdates ishlamaydi (Conflict) — polling'dan oldin o'chiramiz
        try:
            await bot.delete_webhook(drop_pending_updates=False)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Webhook o'chirilmadi: %s", exc)
        await _set_commands(bot)
        await _set_menu_button(bot)
        heartbeat = asyncio.create_task(_heartbeat())
        # SIGINT/SIGTERM kelganda polling ohista to'xtaydi (aiogram handle_signals)
        try:
            await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types(), handle_signals=True)
        finally:
            heartbeat.cancel()
    finally:
        await dp.fsm.events_isolation.close()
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
    from .keyboards import mini_app_url

    if mini_app_url():
        print(f"Mini App: {mini_app_url()}")
    else:
        print(f"Mini App o'chiq: MINI_APP_URL HTTPS domen emas ({settings.MINI_APP_URL!r}).")
    if not settings.TELEGRAM_BOT_TOKEN:
        print("DIQQAT: TELEGRAM_BOT_TOKEN bo'sh — bot ishga tushmaydi.")
        return 1
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m bot.main", description="autozapchast.uz Telegram boti")
    parser.add_argument("--check", action="store_true", help="sozlamalarni tekshirish va chiqish")
    parser.add_argument("--health", action="store_true", help="healthcheck: polling sikli tirikmi")
    args = parser.parse_args(argv)
    if args.health:
        return health()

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
