"""Tanilmagan xabarlar: menyuga yo'naltirish."""

from aiogram import Router
from aiogram.filters import StateFilter
from aiogram.types import Message
from django.utils.translation import gettext as _

from .. import keyboards as kb

router = Router(name="fallback")


async def hint(message: Message) -> None:
    await message.answer(
        _(
            "I did not understand. To find a part, press \"📝 Request a part\". "
            "To check a status, press \"📦 My orders\" or type the number (for example, Z-2026-000123)."
        ),
        reply_markup=kb.main_menu(),
    )


@router.message(StateFilter(None))
async def unknown(message: Message):
    await hint(message)


@router.message()
async def unknown_in_state(message: Message):
    # Holatda kutilmagan turdagi xabar (masalan, stiker) — holat saqlanadi
    await message.answer(_("Please send text or a photo, or press /cancel."))
