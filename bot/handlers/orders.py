"""Mijoz: "Mening buyurtmalarim", raqam bo'yicha holat, "aniqlik kerak" xabariga javob."""

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.types import Message
from apps.notifications.telegram import SAFE_LIMIT, tg_len, truncate_html
from django.utils.translation import gettext as _

from .. import keyboards as kb
from .. import services
from ..utils import TextIs, db, esc

router = Router(name="orders")


def record_text(info: services.RecordInfo, with_link: bool = True) -> str:
    title = _("Request") if info.kind == "inquiry" else _("Order")
    lines = [f"<b>{esc(title)} {esc(info.number)}</b> — {esc(info.status_display)}"]
    lines += [esc(x) for x in info.extra]
    if with_link and not services.is_button_url(info.url):
        # Tugma qo'yib bo'lmasa (masalan, test serverida) havolani matnda beramiz
        lines.append(esc(info.url))
    return truncate_html("\n".join(lines), limit=1500)


@router.message(Command("orders"))
@router.message(TextIs(kb.BTN_ORDERS))
async def my_orders(message: Message, lang: str):
    data = await db(services.list_customer_records, message.from_user.id, lang)
    records = data["orders"] + data["inquiries"]
    if not records:
        if not data["known"]:
            text = _(
                "We could not find your requests yet. Send a request with \"📝 Request a part\", "
                "or open the status link from the website or SMS — this chat will receive its updates."
            )
        else:
            text = _("You have no open requests or orders. Press \"📝 Request a part\" to send a new one.")
        await message.answer(text, reply_markup=kb.main_menu())
        return
    # Telegram 4096 belgi chegarasi: bloklar butunligicha qo'shiladi (HTML hech qachon o'rtasidan kesilmaydi)
    text = _("<b>Your open requests and orders</b>")
    shown = []
    for record in records:
        block = "\n\n" + record_text(record)
        if tg_len(text + block) > SAFE_LIMIT:
            break
        text += block
        shown.append(record)
    buttons = [(f"{r.number} — {r.status_display}", r.url) for r in shown]
    await message.answer(text, reply_markup=kb.url_kb(buttons))


async def accept_answer(message: Message, replied_text: str = "") -> bool:
    """Menejer savoliga javobni (matn yoki rasm) so'rovga qo'shadi. False — qo'shiladigan so'rov topilmadi."""
    photo_id = message.photo[-1].file_id if message.photo else ""
    text = message.text or message.caption or ""
    inquiry = await db(services.append_customer_reply, message.from_user.id, replied_text, text, photo_id)
    if inquiry is None:
        return False
    await message.answer(
        _("✅ Thank you! Your answer was added to request %(number)s and sent to the manager.")
        % {"number": esc(inquiry.number)},
        reply_markup=kb.main_menu(),
    )
    return True


@router.message(StateFilter(None), F.photo)
async def photo_answer(message: Message):
    """Mijoz rasm yubordi: javob sifatida (raqamli xabarga) yoki shunchaki — aniqlik so'ralgan so'rovga."""
    replied = message.reply_to_message
    replied_text = (replied.text or replied.caption or "") if replied else ""
    if services.parse_number(replied_text) and await accept_answer(message, replied_text):
        return
    if await accept_answer(message):
        return
    from .fallback import hint

    await hint(message)


@router.message(StateFilter(None), F.reply_to_message, F.text, ~F.text.startswith("/"))
async def reply_to_bot(message: Message, lang: str):
    """Mijoz bot xabariga (masalan, "aniqlik kerak") javob yozdi."""
    replied = message.reply_to_message
    replied_text = replied.text or replied.caption or ""
    if replied.from_user and replied.from_user.is_bot and services.parse_number(replied_text):
        if await accept_answer(message, replied_text):
            return
    await number_lookup(message, lang)


@router.message(StateFilter(None), F.text.regexp(services.NUMBER_RE))
async def number_lookup(message: Message, lang: str):
    info = await db(services.find_own_record, message.from_user.id, message.text or "", lang)
    if info is None:
        if not services.parse_number(message.text or ""):
            from .fallback import hint

            await hint(message)
            return
        await message.answer(
            _("Nothing found with this number among your requests and orders."), reply_markup=kb.main_menu()
        )
        return
    await message.answer(record_text(info), reply_markup=kb.url_kb([(_("Open"), info.url)]))
