"""Bot klaviaturalari. Matnlar faol tilda (middleware `translation.override` o'rnatadi)."""

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    MenuButtonWebApp,
    ReplyKeyboardMarkup,
    WebAppInfo,
)
from django.conf import settings
from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop

from . import services

# Asosiy menyu tugmalari (msgid). Tugma bosilganda matn barcha tillardagi tarjimalar bilan solishtiriladi.
BTN_REQUEST = gettext_noop("📝 Request a part")
BTN_ORDERS = gettext_noop("📦 My orders")
BTN_CONTACTS = gettext_noop("☎️ Contacts")
BTN_LANGUAGE = gettext_noop("🌐 Language")
BTN_CANCEL = gettext_noop("❌ Cancel")
BTN_NO_VIN = gettext_noop("🤷 I don't know the VIN")
BTN_DONE = gettext_noop("✅ Done")
BTN_SHARE_CONTACT = gettext_noop("📱 Share my phone number")
BTN_OPEN_APP = gettext_noop("🛒 Open app")
# Bot menyusi tugmasi (chat yonidagi) — qisqa, emojisiz
MENU_OPEN_APP = gettext_noop("Open app")


def _reply(rows, placeholder: str | None = None) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t) if isinstance(t, str) else t for t in row] for row in rows],
        resize_keyboard=True,
        input_field_placeholder=placeholder,
    )


def main_menu() -> ReplyKeyboardMarkup:
    return _reply([[_(BTN_REQUEST)], [_(BTN_ORDERS), _(BTN_CONTACTS)], [_(BTN_LANGUAGE)]])


def cancel_kb() -> ReplyKeyboardMarkup:
    return _reply([[_(BTN_CANCEL)]])


def vin_kb() -> ReplyKeyboardMarkup:
    return _reply([[_(BTN_NO_VIN)], [_(BTN_CANCEL)]], placeholder="JTMHV05J604123456")


def parts_kb() -> ReplyKeyboardMarkup:
    return _reply([[_(BTN_DONE)], [_(BTN_CANCEL)]])


def contact_kb(known_phone: str = "") -> ReplyKeyboardMarkup:
    rows = [[KeyboardButton(text=_(BTN_SHARE_CONTACT), request_contact=True)]]
    if known_phone:
        rows.append([KeyboardButton(text=f"✅ {known_phone}")])
    rows.append([KeyboardButton(text=_(BTN_CANCEL))])
    return _reply(rows, placeholder="+998 90 123 45 67")


def language_kb() -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=label, callback_data=f"lang:{code}")
        for code, label in services.LANGUAGE_LABELS.items()
    ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons[:2], buttons[2:]])


def regions_kb(regions: list[tuple[int, str]]) -> InlineKeyboardMarkup:
    rows, row = [], []
    for region_id, name in regions:
        row.append(InlineKeyboardButton(text=name, callback_data=f"reg:{region_id}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=_("✅ Confirm and send"), callback_data="req:confirm")],
            [
                InlineKeyboardButton(text=_("🔄 Start over"), callback_data="req:restart"),
                InlineKeyboardButton(text=_("❌ Cancel"), callback_data="req:cancel"),
            ],
        ]
    )


def url_kb(items: list[tuple[str, str]]) -> InlineKeyboardMarkup | None:
    """[(matn, url)] → URL tugmalar. Telegram qabul qilmaydigan manzillar (localhost) tashlab ketiladi."""
    rows = [[InlineKeyboardButton(text=text, url=url)] for text, url in items if services.is_button_url(url)]
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


def from_dicts(buttons: list | None) -> InlineKeyboardMarkup | None:
    """apps.notifications formatidagi tugmalar ([[{"text", "url"|"callback_data"}]]) → aiogram klaviaturasi."""
    rows = []
    for row in buttons or []:
        new_row = []
        for button in row:
            if "url" in button:
                if services.is_button_url(button["url"]):
                    new_row.append(InlineKeyboardButton(text=button["text"], url=button["url"]))
            else:
                new_row.append(InlineKeyboardButton(text=button["text"], callback_data=button["callback_data"]))
        if new_row:
            rows.append(new_row)
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


def reply_templates_kb(inquiry_id: int, templates: list[tuple[int, str]]) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=title[:60], callback_data=f"rtpl:{inquiry_id}:{pk}") for pk, title in templates
    ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons[i:i + 2] for i in range(0, len(buttons), 2)])


def manager_list_kb(lines: list[tuple[int, str]]) -> InlineKeyboardMarkup | None:
    rows = [
        [InlineKeyboardButton(text=label[:60], callback_data=f"inq:{inquiry_id}:show")]
        for inquiry_id, label in lines
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


# --- Telegram Mini App ------------------------------------------------------------------------------


def mini_app_url() -> str:
    """Mini App manzili (`MINI_APP_URL`). Telegram faqat HTTPS domenni qabul qiladi — aks holda bo'sh."""
    from apps.telegram_app.utils import is_https_url

    url = getattr(settings, "MINI_APP_URL", "") or ""
    return url if is_https_url(url) else ""


def web_app_kb() -> InlineKeyboardMarkup | None:
    """"🛒 Ilovani ochish" (web_app) tugmasi. MINI_APP_URL sozlanmagan bo'lsa — None."""
    url = mini_app_url()
    if not url:
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=_(BTN_OPEN_APP), web_app=WebAppInfo(url=url))]]
    )


def menu_button() -> MenuButtonWebApp | None:
    """Chat yonidagi menyu tugmasi Mini App'ni ochadi (faol tilda). MINI_APP_URL sozlanmagan bo'lsa — None."""
    url = mini_app_url()
    if not url:
        return None
    return MenuButtonWebApp(text=_(MENU_OPEN_APP), web_app=WebAppInfo(url=url))
