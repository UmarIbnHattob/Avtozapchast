"""Menejer: xabarlardagi tezkor tugmalar (inq:<id>:<amal>), /new, /panel.

Yangi so'rov va buyurtma xabarlarini Django tomoni (apps.notifications) yuboradi —
bot faqat tugmalarni qayta ishlaydi.
"""

import logging

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from apps.notifications.telegram import (
    SAFE_LIMIT,
    html_to_plain,
    tg_len,
    truncate_html,
    truncate_plain,
)
from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext as _

from .. import keyboards as kb
from .. import services
from ..states import ManagerForm
from ..utils import TextIs, db, esc

logger = logging.getLogger("bot")
router = Router(name="manager")


def _parse(data: str) -> tuple[int, str] | None:
    parts = (data or "").split(":")
    if len(parts) != 3:
        return None
    try:
        return int(parts[1]), parts[2]
    except ValueError:
        return None


async def _mark_message(message: Message | None, line: str) -> None:
    """Asl xabarga natija qatorini qo'shadi (tugmalar saqlanadi — keyingi amal uchun)."""
    if message is None or not getattr(message, "html_text", None):
        return
    stamp = timezone.localtime().strftime("%H:%M")
    suffix = f"\n\n✔️ {esc(line)} ({stamp})"
    # Asl matn HTML'ni buzmasdan qisqartiriladi, natija qatori doim ko'rinadi
    text = truncate_html(message.html_text, limit=SAFE_LIMIT - tg_len(suffix)) + suffix
    try:
        await message.edit_text(text, reply_markup=message.reply_markup)
    except TelegramBadRequest as exc:
        logger.info("Xabar tahrirlanmadi: %s", exc)


@router.callback_query(F.data.startswith("inq:"))
async def inquiry_action(callback: CallbackQuery, state: FSMContext):
    parsed = _parse(callback.data)
    if parsed is None:
        await callback.answer()
        return
    inquiry_id, action = parsed
    user_id = callback.from_user.id
    manager = await db(services.get_manager, user_id)
    if manager is None:
        await callback.answer(_("Access denied."), show_alert=True)
        return

    if action == "show":
        card = await db(services.inquiry_card, inquiry_id)
        await callback.answer()
        if card is None:
            await callback.bot.send_message(user_id, _("Request not found."))
            return
        text, buttons = card
        try:
            await callback.bot.send_message(user_id, truncate_html(text), reply_markup=kb.from_dicts(buttons))
        except TelegramBadRequest as exc:
            logger.error("So'rov kartasi yuborilmadi: %s", exc)
            await callback.bot.send_message(
                user_id, truncate_plain(html_to_plain(text)), parse_mode=None, reply_markup=kb.from_dicts(buttons)
            )
        return

    if action == "needs_info":
        ok, info = await db(services.manager_can_act, user_id, inquiry_id)
        if not ok:
            await callback.answer(info, show_alert=True)
            return
        await state.set_state(ManagerForm.needs_info)
        await state.update_data(inquiry_id=inquiry_id)
        await callback.answer()
        await callback.bot.send_message(
            user_id,
            _("%(number)s: write what the customer needs to clarify. The text will be sent to the customer.")
            % {"number": esc(info)},
            reply_markup=kb.cancel_kb(),
        )
        templates = await db(services.reply_templates)
        if templates:
            await callback.bot.send_message(
                user_id, _("Or choose a ready question — it is sent to the customer right away:"),
                reply_markup=kb.reply_templates_kb(inquiry_id, templates),
            )
        return

    result = await db(services.manager_action, user_id, inquiry_id, action)
    await callback.answer(result.message[:190], show_alert=not result.ok)
    if result.ok:
        await _mark_message(callback.message, result.message)


@router.message(ManagerForm.needs_info, F.text, ~TextIs(kb.BTN_CANCEL), ~F.text.startswith("/"))
async def needs_info_text(message: Message, state: FSMContext):
    data = await state.get_data()
    result = await db(services.manager_action, message.from_user.id, data.get("inquiry_id"), "needs_info", message.text)
    if not result.ok:
        await message.answer(esc(result.message))
        if result.inquiry is None:
            await state.clear()
        return
    await state.clear()
    await message.answer(_sent_text(result), reply_markup=kb.main_menu())


def _sent_text(result) -> str:
    """Mijozga xabar haqiqatan qaysi kanal orqali ketishiga qarab javob (yolg'on "yuborildi" yo'q)."""
    if result.channel == "telegram":
        note = _("The message has been sent to the customer in Telegram.")
    elif result.channel == "sms":
        note = _("The message has been sent to the customer by SMS.")
    else:
        phone = result.inquiry.customer.phone if result.inquiry else ""
        note = "⚠️ " + _(
            "The customer has no Telegram and SMS is off — the message was NOT delivered. Please call: %(phone)s"
        ) % {"phone": esc(phone or "—")}
    return "✅ " + esc(result.message) + "\n" + note


@router.callback_query(F.data.startswith("rtpl:"))
async def reply_template(callback: CallbackQuery, state: FSMContext):
    """Tayyor savol bosildi: mijozga darhol yuboriladi."""
    parsed = _parse(callback.data)
    if parsed is None or not parsed[1].isdigit():
        await callback.answer()
        return
    result = await db(services.send_reply_template, callback.from_user.id, parsed[0], int(parsed[1]))
    if not result.ok:
        await callback.answer(result.message[:190], show_alert=True)
        return
    await callback.answer()
    if await state.get_state() == ManagerForm.needs_info.state:
        await state.clear()
    if callback.message is not None:
        try:  # ikkinchi marta bosilib, xuddi shu savol qayta ketmasin
            await callback.bot.delete_message(callback.message.chat.id, callback.message.message_id)
        except TelegramBadRequest as exc:
            logger.info("Tugmalar o'chirilmadi: %s", exc)
    await callback.bot.send_message(
        callback.from_user.id, _sent_text(result) + "\n\n" + esc(result.inquiry.clarification_message),
        reply_markup=kb.main_menu(),
    )


@router.message(ManagerForm.needs_info, ~F.text)
async def needs_info_wrong(message: Message):
    await message.answer(_("Send the text of the message or press /cancel."))


@router.message(Command("panel"))
async def panel(message: Message):
    if not await db(services.get_manager, message.from_user.id):
        from .fallback import hint

        await hint(message)
        return
    url = settings.SITE_URL + "/manager/"
    counts = await db(services.open_counts)
    text = _(
        "New requests: %(new)s\nOpen requests: %(open)s\nOrders to confirm: %(to_confirm)s\nOrders awaiting advance payment: %(awaiting)s"
    ) % {"new": counts["new"], "open": counts["open"], "to_confirm": counts["to_confirm"], "awaiting": counts["awaiting_advance"]}
    if not services.is_button_url(url):
        text += "\n" + esc(url)
    await message.answer(text, reply_markup=kb.url_kb([(_("Open the manager panel"), url)]))


@router.message(Command("new"))
async def new_inquiries(message: Message):
    if not await db(services.get_manager, message.from_user.id):
        from .fallback import hint

        await hint(message)
        return
    inquiries = await db(services.latest_open_inquiries, 10)
    if not inquiries:
        await message.answer(_("No open requests. 👍"))
        return
    lines = await db(services.manager_inquiry_lines, inquiries)
    text = _("<b>Open requests (latest %(count)s)</b>") % {"count": len(lines)}
    text += "\n" + _("Tap a request to see details and action buttons.")
    await message.answer(text, reply_markup=kb.manager_list_kb(lines))
