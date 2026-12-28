"""Tanilmagan xabarlar: menyuga yo'naltirish."""

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from apps.core.utils import is_standard_vin
from django.utils.translation import gettext as _

from .. import keyboards as kb
from .. import services

router = Router(name="fallback")


async def hint(message: Message) -> None:
    await message.answer(
        _(
            "I did not understand. To find a part, press \"📝 Request a part\". "
            "To check a status, press \"📦 My orders\" or type the number (for example, Z-2026-000123)."
        ),
        reply_markup=kb.main_menu(),
    )


@router.message(StateFilter(None), F.text)
async def unknown_text(message: Message, state: FSMContext):
    from .orders import accept_answer

    # Menejer aniqlik so'ragan bo'lsa, mijoz "javob berish" ni bosmay yozgani ham shu so'rovga javob
    if await accept_answer(message):
        return
    # Mijoz menyusiz to'g'ridan-to'g'ri 17 belgili VIN yuborsa — so'rovni shu VIN bilan boshlaymiz
    vin = services.validate_vin(message.text)
    if vin and is_standard_vin(vin):
        from .request import begin_with_vin

        await begin_with_vin(message, state, vin)
        return
    await hint(message)


@router.message(StateFilter(None))
async def unknown(message: Message):
    await hint(message)


@router.message()
async def unknown_in_state(message: Message):
    # Holatda kutilmagan turdagi xabar (masalan, stiker) — holat saqlanadi
    await message.answer(_("Please send text or a photo, or press /cancel."))
