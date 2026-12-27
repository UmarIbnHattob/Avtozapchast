"""/start (deep-link), til, kontaktlar, bekor qilish, saytga Telegram orqali kirish, Mini App tugmasi."""

import logging

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from django.conf import settings
from django.utils import translation
from django.utils.translation import gettext as _

from apps.core.utils import social_handle

from .. import keyboards as kb
from .. import services
from ..states import LoginForm, RequestForm
from ..utils import TextIs, db, drop_markup, esc
from .orders import record_text

router = Router(name="common")
logger = logging.getLogger("bot")


async def send_menu(message: Message, text: str | None = None) -> None:
    await message.answer(
        text or _("Choose an action from the menu below. You can also type the request or order number."),
        reply_markup=kb.main_menu(),
    )


async def set_chat_menu_button(bot, chat_id: int) -> None:
    """Shu chat uchun menyu tugmasi Mini App'ni ochadi (foydalanuvchi tilida). Sozlanmagan bo'lsa — hech narsa."""
    button = kb.menu_button()
    if button is None or bot is None:
        return
    try:
        await bot.set_chat_menu_button(chat_id=chat_id, menu_button=button)
    except Exception as exc:  # noqa: BLE001 — menyu tugmasi muhim emas, bot ishlashda davom etadi
        logger.warning("Menyu tugmasi o'rnatilmadi: %s", exc)


async def send_welcome(message: Message, text: str) -> None:
    """Xush kelibsiz matni: Mini App sozlangan bo'lsa "🛒 Ilovani ochish" (web_app) tugmasi bilan, keyin menyu."""
    app_kb = kb.web_app_kb()
    if app_kb is None:
        await send_menu(message, text)
        return
    await message.answer(text, reply_markup=app_kb)
    await send_menu(message)
    await set_chat_menu_button(message.bot, message.chat.id)


def _welcome() -> str:
    return _(
        "Welcome to <b>autozapchast.uz</b>!\n\n"
        "We bring rare parts for foreign cars and trucks from abroad to order. "
        "Send us the VIN and the part name — the manager will find it and send prices here."
    )


async def _ask_language(message: Message) -> None:
    await message.answer(
        "Tilni tanlang · Тилни танланг · Выберите язык · Choose a language", reply_markup=kb.language_kb()
    )


# --- /start ---------------------------------------------------------------------------------


@router.message(CommandStart(deep_link=True))
async def start_deep_link(message: Message, command: CommandObject, state: FSMContext, lang: str, lang_known: bool):
    await state.clear()
    payload = (command.args or "").strip()
    kind, _sep, token = payload.partition("_")
    user = message.from_user
    if not lang_known:
        # Havola orqali kelgan yangi foydalanuvchi: tilni Telegram sozlamasidan olamiz (keyin /lang bilan o'zgartiradi)
        await db(services.set_language, user.id, lang)

    if kind == "login" and token:
        result = await db(services.check_login_token, token)
        if result != services.LoginResult.OK:
            await send_menu(message, _login_error(result))
            return
        await state.set_state(LoginForm.contact)
        await state.update_data(token=token)
        site = esc(settings.SITE_DOMAIN)
        await message.answer(
            _(
                "You are logging in to the website <b>%(site)s</b>.\n\n"
                "Share your phone number with the button below. The bot will then send you a one-time code — "
                "enter it on the %(site)s login page.\n\n"
                "⚠️ If you did not open the login page on %(site)s yourself just now, do not share your number "
                "and do not give the code to anyone."
            )
            % {"site": site}
            + "\n\n"
            + _(
                "By sharing your phone number you agree to the processing of your personal data "
                "according to the privacy policy: %(url)s"
            )
            % {"url": esc(services.privacy_url(lang))},
            reply_markup=kb.contact_kb(),
        )
        return

    if kind in ("inq", "ord") and token:
        # Havola faqat SHU yozuv xabarlariga obuna qiladi — Telegram akkaunti mijozga bog'lanmaydi
        info, linked = await db(
            services.subscribe_by_token, "inquiry" if kind == "inq" else "order", token, user.id, lang
        )
        if info is None:
            await send_menu(message, _("The link is invalid or outdated."))
            return
        text = record_text(info)
        if linked:
            text += "\n\n" + _("Status updates will be sent to this chat.")
        await message.answer(text, reply_markup=kb.url_kb([(_("Open"), info.url)]))
        await send_menu(message)
        return

    await _start_plain(message, lang_known)


@router.message(CommandStart())
async def start(message: Message, state: FSMContext, lang_known: bool):
    await state.clear()
    await _start_plain(message, lang_known)


async def _start_plain(message: Message, lang_known: bool) -> None:
    if not lang_known:
        await _ask_language(message)
        return
    text = _welcome()
    if await db(services.get_manager, message.from_user.id):
        text += "\n\n" + _("Manager commands: /new — open requests, /panel — manager panel.")
    await send_welcome(message, text)


# --- Til -------------------------------------------------------------------------------------


@router.message(Command("lang", "language"))
@router.message(TextIs(kb.BTN_LANGUAGE))
async def choose_language(message: Message):
    await _ask_language(message)


@router.callback_query(F.data.startswith("lang:"))
async def set_language(callback: CallbackQuery):
    code = callback.data.split(":", 1)[1]
    code = await db(services.set_language, callback.from_user.id, code)
    with translation.override(code):
        await callback.answer(services.LANGUAGE_LABELS.get(code, code))
        await drop_markup(callback.message)
        await send_welcome(callback.message, _welcome())


# --- Bekor qilish va kontaktlar ------------------------------------------------------------------


@router.message(Command("cancel"))
@router.message(TextIs(kb.BTN_CANCEL))
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await send_menu(message, _("Cancelled."))


@router.message(Command("contacts"))
@router.message(TextIs(kb.BTN_CONTACTS))
async def contacts(message: Message):
    info = await db(services.business_contacts)
    lines = [_("<b>Contacts</b>")]
    if info["phone"]:
        lines.append(_("Phone: %(phone)s") % {"phone": esc(info["phone"])})
    if info["telegram"]:
        lines.append(f"Telegram: {esc(social_handle(info['telegram']))}")
    if info["instagram"]:
        lines.append(f"Instagram: @{esc(info['instagram'])}")
    if info["hours"]:
        lines.append(_("Working hours: %(hours)s") % {"hours": esc(info["hours"])})
    lines.append(_("Website: %(url)s") % {"url": esc(info["site"])})
    lines.append("")
    lines.append(_("The fastest way is to send a request right here: press \"📝 Request a part\"."))
    await message.answer("\n".join(lines), reply_markup=kb.main_menu())


@router.message(Command("app"))
async def open_app(message: Message):
    """Mini App'ni ochish tugmasi (bot menyusidagi tugma bilan bir xil)."""
    app_kb = kb.web_app_kb()
    if app_kb is None:
        await send_menu(message, _("Website: %(url)s") % {"url": esc(settings.SITE_URL)})
        return
    await message.answer(_("Open the autozapchast.uz app right here in Telegram:"), reply_markup=app_kb)


@router.message(Command("help"))
async def help_command(message: Message):
    await send_menu(
        message,
        _(
            "/start — main menu\n/request — request a part\n/orders — my requests and orders\n"
            "/lang — change language\n/cancel — cancel the current step"
        ),
    )


# --- Saytga kirish: kontakt -----------------------------------------------------------------------


def _login_error(result: str) -> str:
    return {
        services.LoginResult.NOT_FOUND: _("The login link is invalid. Open the login page on the website again."),
        services.LoginResult.EXPIRED: _("The login link has expired. Open the login page on the website again."),
        services.LoginResult.USED: _("This login link has already been used. Open the login page on the website again."),
        services.LoginResult.MISMATCH: _("Please share your own phone number with the button below."),
        services.LoginResult.BAD_PHONE: _("This phone number cannot be used. Please contact us."),
    }.get(result, _("Something went wrong. Please try again."))


@router.message(LoginForm.contact, F.contact)
async def login_contact(message: Message, state: FSMContext, lang: str):
    data = await state.get_data()
    contact = message.contact
    user = message.from_user
    name = " ".join(x for x in (contact.first_name, contact.last_name) if x) or user.full_name
    outcome = await db(
        services.confirm_login, data.get("token", ""), user.id, contact.user_id, contact.phone_number, name,
        user.username or "", lang,
    )
    if outcome.result == services.LoginResult.MISMATCH:
        await message.answer(_login_error(outcome.result), reply_markup=kb.contact_kb())
        return
    await state.clear()
    if outcome.result == services.LoginResult.OK:
        await send_menu(
            message,
            _(
                "✅ Your login code for %(site)s: <code>%(code)s</code>\n\n"
                "Enter it on the website login page. Do not give this code to anyone — "
                "our staff will never ask for it."
            )
            % {"site": esc(settings.SITE_DOMAIN), "code": outcome.code},
        )
    else:
        await send_menu(message, _login_error(outcome.result))


@router.message(LoginForm.contact, ~F.text.startswith("/"))
async def login_waiting(message: Message):
    await message.answer(
        _("Press the \"📱 Share my phone number\" button below or /cancel."), reply_markup=kb.contact_kb()
    )


@router.message(~StateFilter(RequestForm.contact), F.contact)
async def contact_outside_flow(message: Message, state: FSMContext, lang: str):
    """O'z kontakti kirish tokenisiz keldi (masalan, Mini App'dagi "Raqamni ulashish" — requestContact):
    Telegram tasdiqlagan kontakt mijozga bog'lanadi, Mini App esa /tg/status/ orqali mijozni o'zi kiritadi.
    So'rov shaklidagi telefon qadamidan tashqari istalgan holatda ishlaydi (holat o'zgarmaydi)."""
    contact = message.contact
    user = message.from_user
    customer = await db(
        services.save_verified_contact, user.id, contact.user_id, contact.phone_number,
        " ".join(x for x in (contact.first_name, contact.last_name) if x), user.username or "", lang,
    )
    in_flow = await state.get_state() is not None
    if customer is None:
        text = _("Please share your own phone number.")
    else:
        text = _("✅ Your phone number is saved.")
        if kb.mini_app_url():
            text += "\n\n" + _("If you opened our app, return to it — you will be logged in automatically.")
    if in_flow:
        # Boshqa jarayon (masalan, so'rov) davom etadi — uning klaviaturasini almashtirmaymiz
        await message.answer(text)
    else:
        await send_menu(message, text)
