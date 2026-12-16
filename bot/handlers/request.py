"""Mijoz: qism so'rovi (FSM).

1) VIN yoki texpasport rasmi yoki "VIN bilmayman" → marka/model/yil matni;
2) qismlar (har biri alohida xabar yoki qator, ixtiyoriy rasm), "✅ Tayyor";
3) telefon (kontakt tugmasi yoki yozib), 4) viloyat, 5) tasdiqlash (rozilik matni bilan).

FSM ma'lumotida faqat JSON qiymatlar saqlanadi (Redis): rasmlar Telegram `file_id` ko'rinishida,
yuklab olish faqat tasdiqlashda.
"""

import io
import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from .. import keyboards as kb
from .. import services
from ..states import RequestForm
from ..utils import TextIs, db, esc

logger = logging.getLogger("bot")
router = Router(name="request")

MAX_PHOTO_BYTES = 10 * 1024 * 1024


def _image_file_id(message: Message) -> str:
    """Rasm (eng katta o'lcham) yoki rasm sifatida yuborilgan fayl."""
    if message.photo:
        return message.photo[-1].file_id
    doc = message.document
    if doc and (doc.mime_type or "").startswith("image/") and (doc.file_size or 0) <= MAX_PHOTO_BYTES:
        return doc.file_id
    return ""


# --- 1. VIN -----------------------------------------------------------------------------------


@router.message(Command("request"))
@router.message(TextIs(kb.BTN_REQUEST))
async def start_request(message: Message, state: FSMContext):
    await state.clear()
    await state.set_state(RequestForm.vin)
    await state.update_data(items=[], vin="", vehicle_text="", reg_photo="", pending_photo="")
    await message.answer(
        _(
            "<b>Step 1 of 4. Vehicle</b>\n\n"
            "Send the VIN (17 characters) or the frame number of your vehicle — it is written in the "
            "registration certificate (texpasport). You can also send a photo of the registration certificate.\n\n"
            "If you don't know the VIN, press the button below."
        ),
        reply_markup=kb.vin_kb(),
    )


async def begin_with_vin(message: Message, state: FSMContext, vin: str):
    """Menyusiz yuborilgan VIN bilan so'rovni boshlash."""
    await state.clear()
    await state.update_data(items=[], vin=vin, vehicle_text="", reg_photo="", pending_photo="")
    await _ask_parts(message, state, _("✅ VIN: <code>%(vin)s</code>") % {"vin": esc(vin)} + "\n\n")


async def _ask_vehicle(message: Message, state: FSMContext):
    await state.set_state(RequestForm.vehicle)
    await message.answer(
        _("Write the make, model and year of the vehicle. For example: <i>Toyota Land Cruiser 200 2015</i>"),
        reply_markup=kb.cancel_kb(),
    )


async def _ask_parts(message: Message, state: FSMContext, prefix: str = ""):
    await state.set_state(RequestForm.parts)
    await message.answer(
        prefix
        + _(
            "<b>Step 2 of 4. Parts</b>\n\n"
            "Write the parts you need — one per message or one per line. "
            "Add the quantity at the end if needed: <i>Front shock absorber x2</i>.\n"
            "You can attach a photo of the old part: send the photo with the part name as the caption.\n\n"
            "When finished, press \"✅ Done\"."
        ),
        reply_markup=kb.parts_kb(),
    )


@router.message(RequestForm.vin, TextIs(kb.BTN_NO_VIN))
async def no_vin(message: Message, state: FSMContext):
    await _ask_vehicle(message, state)


@router.message(RequestForm.vin, F.photo | F.document)
async def vin_photo(message: Message, state: FSMContext):
    file_id = _image_file_id(message)
    if not file_id:
        await message.answer(_("Please send a photo (JPG or PNG up to 10 MB)."))
        return
    await state.update_data(reg_photo=file_id)
    await _ask_parts(message, state, _("✅ Registration certificate photo received.") + "\n\n")


@router.message(RequestForm.vin, F.text)
async def vin_text(message: Message, state: FSMContext):
    vin = services.validate_vin(message.text)
    if not vin:
        await message.answer(
            _(
                "This does not look like a VIN or frame number. Check it and send again, "
                "send a photo of the registration certificate, or press \"🤷 I don't know the VIN\"."
            ),
            reply_markup=kb.vin_kb(),
        )
        return
    await state.update_data(vin=vin)
    await _ask_parts(message, state, _("✅ VIN: <code>%(vin)s</code>") % {"vin": esc(vin)} + "\n\n")


@router.message(RequestForm.vehicle, F.text)
async def vehicle_text(message: Message, state: FSMContext):
    text = message.text.strip()
    if len(text) < 2:
        await message.answer(_("Write the make and model, for example: Hyundai Sonata 2019."))
        return
    vehicle = await db(services.match_vehicle, text)
    await state.update_data(**vehicle)
    await _ask_parts(message, state)


# --- 2. Qismlar --------------------------------------------------------------------------------


async def _added(message: Message, items: list, note: str = ""):
    lines = [note] if note else []
    lines.append(_("Parts in the request: %(count)s.") % {"count": len(items)})
    lines.append(_("Send more or press \"✅ Done\"."))
    await message.answer("\n".join(lines), reply_markup=kb.parts_kb())


def _merge(items: list, new: list, photo: str = "") -> tuple[list, bool]:
    """Yangi qismlarni qo'shadi; `photo` birinchi yangi qismga biriktiriladi. (ro'yxat, chegara oshdimi)."""
    if photo and new:
        new[0]["photo"] = photo
    room = services.MAX_ITEMS - len(items)
    return items + new[: max(room, 0)], len(new) > room


@router.message(RequestForm.parts, TextIs(kb.BTN_DONE))
async def parts_done(message: Message, state: FSMContext):
    data = await state.get_data()
    if not data.get("items"):
        await message.answer(_("Add at least one part."), reply_markup=kb.parts_kb())
        return
    await _ask_contact(message, state)


@router.message(RequestForm.parts, F.photo | F.document)
async def part_photo(message: Message, state: FSMContext):
    file_id = _image_file_id(message)
    if not file_id:
        await message.answer(_("Please send a photo (JPG or PNG up to 10 MB)."))
        return
    data = await state.get_data()
    items = data.get("items") or []
    caption_items = services.parse_part_lines(message.caption or "")
    if caption_items:
        items, overflow = _merge(items, caption_items, file_id)
        await state.update_data(items=items)
        await _added(message, items, _("Maximum %(n)s parts per request.") % {"n": services.MAX_ITEMS} if overflow else "")
        return
    if items and not items[-1].get("photo"):
        items[-1]["photo"] = file_id
        await state.update_data(items=items)
        await _added(message, items, _("📷 Photo attached to: %(name)s") % {"name": esc(items[-1]["name"])})
        return
    await state.update_data(pending_photo=file_id)
    await message.answer(_("📷 Photo received. Now write the name of this part."), reply_markup=kb.parts_kb())


@router.message(RequestForm.parts, F.text)
async def part_text(message: Message, state: FSMContext):
    new = services.parse_part_lines(message.text)
    if not new:
        await message.answer(_("Write the part name."))
        return
    data = await state.get_data()
    items, overflow = _merge(data.get("items") or [], new, data.get("pending_photo") or "")
    await state.update_data(items=items, pending_photo="")
    await _added(message, items, _("Maximum %(n)s parts per request.") % {"n": services.MAX_ITEMS} if overflow else "")


# --- 3. Telefon -------------------------------------------------------------------------------


async def _ask_contact(message: Message, state: FSMContext):
    known = await db(services.known_contact, message.from_user.id)
    await state.update_data(known_phone=known["phone"], known_region=known["region_id"], name=known["name"])
    await state.set_state(RequestForm.contact)
    await message.answer(
        _(
            "<b>Step 3 of 4. Phone</b>\n\n"
            "Share your phone number so the manager can contact you: press the button below or type the number."
        ),
        reply_markup=kb.contact_kb(known["phone"]),
    )


@router.message(RequestForm.contact, F.contact)
async def contact_shared(message: Message, state: FSMContext, lang: str):
    contact = message.contact
    phone = services.normalize_phone("+" + (contact.phone_number or "").lstrip("+"))
    if not phone:
        await message.answer(_("Enter a valid phone number."), reply_markup=kb.contact_kb())
        return
    own = contact.user_id == message.from_user.id
    name = " ".join(x for x in (contact.first_name, contact.last_name) if x) if own else ""
    await _save_phone(message, state, phone, own, name or message.from_user.full_name, lang)


@router.message(RequestForm.contact, F.text)
async def contact_typed(message: Message, state: FSMContext, lang: str):
    data = await state.get_data()
    known = data.get("known_phone") or ""
    text = message.text.strip()
    if known and known in text.replace(" ", ""):
        await _save_phone(message, state, known, True, data.get("name") or message.from_user.full_name, lang)
        return
    phone = services.normalize_phone(text)
    if not phone:
        await message.answer(
            _("Enter a valid phone number, for example +998 90 123 45 67."), reply_markup=kb.contact_kb(known)
        )
        return
    await _save_phone(message, state, phone, False, data.get("name") or message.from_user.full_name, lang)


async def _save_phone(message: Message, state: FSMContext, phone: str, verified: bool, name: str, lang: str):
    await state.update_data(phone=phone, phone_verified=verified, name=name)
    await state.set_state(RequestForm.region)
    regions = await db(services.active_regions, lang)
    await message.answer(_("✅ Phone: %(phone)s") % {"phone": esc(phone)}, reply_markup=kb.cancel_kb())
    await message.answer(
        _("<b>Step 4 of 4. Region</b>\n\nChoose the region for delivery:"), reply_markup=kb.regions_kb(regions)
    )


# --- 4. Viloyat --------------------------------------------------------------------------------


@router.callback_query(RequestForm.region, F.data.startswith("reg:"))
async def region_chosen(callback: CallbackQuery, state: FSMContext, lang: str):
    try:
        region_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer()
        return
    await state.update_data(region_id=region_id)
    await state.set_state(RequestForm.confirm)
    await callback.answer()
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:  # noqa: BLE001
        pass
    await _show_summary(callback.message, state, lang)


@router.message(RequestForm.region)
async def region_waiting(message: Message, state: FSMContext, lang: str):
    regions = await db(services.active_regions, lang)
    await message.answer(_("Choose the region with the buttons:"), reply_markup=kb.regions_kb(regions))


# --- 5. Tasdiqlash -----------------------------------------------------------------------------


async def _summary_text(data: dict, lang: str) -> str:
    lines = [_("<b>Check your request</b>"), ""]
    if data.get("vin"):
        lines.append(f"VIN: <code>{esc(data['vin'])}</code>")
    if data.get("vehicle_text"):
        lines.append(_("Vehicle: %(vehicle)s") % {"vehicle": esc(data["vehicle_text"])})
    if data.get("reg_photo"):
        lines.append(_("📷 Registration certificate photo attached"))
    lines.append(_("Parts:"))
    for index, item in enumerate(data.get("items") or [], 1):
        photo = " 📷" if item.get("photo") else ""
        lines.append(f"{index}. {esc(item['name'])} × {item.get('quantity') or 1}{photo}")
    lines.append(_("Phone: %(phone)s") % {"phone": esc(data.get("phone"))})
    region = await db(services.region_name, data.get("region_id"), lang)
    if region:
        lines.append(_("Region: %(region)s") % {"region": esc(region)})
    lines.append("")
    lines.append(
        _(
            "By pressing \"Confirm\" you agree to the processing of your personal data (phone, name, region) "
            "to fulfil the request: %(url)s"
        )
        % {"url": esc(services.privacy_url(lang))}
    )
    return "\n".join(lines)


async def _show_summary(message: Message, state: FSMContext, lang: str):
    data = await state.get_data()
    await message.answer(await _summary_text(data, lang), reply_markup=kb.confirm_kb())


@router.message(RequestForm.confirm)
async def confirm_waiting(message: Message, state: FSMContext, lang: str):
    await _show_summary(message, state, lang)


@router.callback_query(F.data == "req:cancel")
async def request_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer()
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:  # noqa: BLE001
        pass
    await callback.message.answer(_("Cancelled."), reply_markup=kb.main_menu())


@router.callback_query(F.data == "req:restart")
async def request_restart(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:  # noqa: BLE001
        pass
    await start_request(callback.message, state)


async def _download(bot: Bot, file_id: str) -> bytes | None:
    try:
        buffer = io.BytesIO()
        await bot.download(file_id, destination=buffer)
        content = buffer.getvalue()
        return content if len(content) <= MAX_PHOTO_BYTES else None
    except Exception:  # noqa: BLE001 — rasm yuklanmasa ham so'rov yaratiladi
        logger.exception("Rasm yuklab olinmadi")
        return None


@router.callback_query(RequestForm.confirm, F.data == "req:confirm")
async def request_confirm(callback: CallbackQuery, state: FSMContext, bot: Bot, lang: str):
    data = await state.get_data()
    # Ikki marta bosilishidan himoya: holatni darhol tozalaymiz
    await state.set_state(None)
    await callback.answer(_("Sending…"))
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:  # noqa: BLE001
        pass
    file_ids = [data.get("reg_photo")] + [i.get("photo") for i in data.get("items") or []]
    files = {}
    for file_id in filter(None, file_ids):
        content = await _download(bot, file_id)
        if content:
            files[file_id] = content
    user = callback.from_user
    try:
        inquiry = await db(services.create_bot_inquiry, user.id, user.username or "", lang, data, files)
    except ValidationError as exc:
        await state.set_state(RequestForm.confirm)
        await callback.message.answer(" ".join(exc.messages), reply_markup=kb.confirm_kb())
        return
    await state.clear()
    url = await db(services.public_url, inquiry, lang)
    text = _(
        "✅ Request <b>%(number)s</b> has been received!\n\n"
        "The manager will find the part and send prices to this chat. "
        "You can check the status with \"📦 My orders\"."
    ) % {"number": esc(inquiry.number)}
    if not services.is_button_url(url):
        text += "\n" + esc(url)
    await callback.message.answer(text, reply_markup=kb.url_kb([(_("Request status"), url)]))
    await callback.message.answer(_("Main menu"), reply_markup=kb.main_menu())


@router.callback_query(F.data == "req:confirm")
async def request_confirm_stale(callback: CallbackQuery):
    await callback.answer(_("This request has already been sent or cancelled."), show_alert=True)
