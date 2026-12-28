"""Yetkazib beruvchiga (rus yoki ingliz tilida) yuboriladigan tayyor matn.

Matnga mijozning ismi, telefoni, manzili va izohi KIRMAYDI — faqat avtomobil va qismlar.
Qism nomi katalog kategoriyasidan tarjima qilinadi; mijoz yozgan asl nom qavsda qoladi, chunki tarjima taxminiy.
Menejer matnni yuborishdan oldin tahrirlay oladi, hech narsa saqlanmaydi.
"""

import re

from django.utils import translation
from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop

from apps.catalog.services import fold_text, match_categories

LANGUAGES = (("ru", "Русский"), ("en", "English"))

# Mijoz qism yoki avtomobil nomiga yozib yuborgan telefon raqami: +998 90 123-45-67
_UZ_PHONE = re.compile(r"\+?\s*998(?:[\s().-]*\d){9}(?!\d)")

_SIDES = (
    (gettext_noop("front"), {"old", "oldi", "oldingi", "oldinggi", "front", "perednij", "perednie", "perednyaya", "peredniy"}),
    (gettext_noop("rear"), {"orqa", "orqadagi", "orqangi", "rear", "zadnij", "zadnie", "zadnyaya", "zadniy"}),
    (gettext_noop("left"), {"chap", "left", "levyj", "levaya", "levie", "leviy"}),
    (gettext_noop("right"), {"ong", "right", "pravyj", "pravaya", "pravie", "praviy"}),
)

# "Qism", "detal" kabi umumiy so'zlar kategoriya emas: "falon qism" → "Запчасти для прицепов" bo'lib qolmasin
_GENERIC = {"qism", "qismi", "qismlar", "ehtiyot", "detal", "detali", "zapchast", "zapchasti", "part", "parts", "spare"}


def _without_phone(text: str, phone: str = "") -> str:
    text = _UZ_PHONE.sub("", text or "")
    local = re.sub(r"\D", "", phone or "")[-9:]
    if len(local) == 9:  # mijozning o'z raqami 998 siz yozilgan bo'lsa ham: 90 123 45 67
        text = re.sub(r"(?<!\d)" + r"[\s().-]*".join(local) + r"(?!\d)", "", text)
    return re.sub(r"\s{2,}", " ", text).strip(" ,;-—")


def _part_name(name: str, language: str, written_in: str) -> str:
    """"Old amortizator" → "Амортизаторы, перед (Old amortizator)". Topilmasa — faqat asl nom."""
    if written_in == language:
        return name
    words = [word for word in fold_text(name).split() if word not in _GENERIC]
    found = match_categories(" ".join(words), limit=1) if words else []
    translated = getattr(found[0], f"name_{language}", "") if found else ""
    if not translated or fold_text(translated) == fold_text(name):
        return name
    words = set(words)
    if written_in == "en":  # inglizcha "old" — eski, o'zbekcha "old" (oldingi) emas
        words.discard("old")
    sides = [_(side) for side, variants in _SIDES if words & variants]
    return f"{', '.join([translated, *sides])} ({name})"


def supplier_text(inquiry, items, language: str) -> str:
    phone = inquiry.customer.phone or ""
    with translation.override(language):
        lines = [_("Hello! Please send the price and delivery time for:"), ""]
        vehicle = _without_phone(inquiry.vehicle_label, phone)
        if vehicle:
            lines.append(_("Vehicle: %(vehicle)s") % {"vehicle": vehicle})
        if inquiry.vin:
            lines.append(f"VIN: {inquiry.vin}")
        if vehicle or inquiry.vin:
            lines.append("")
        for index, item in enumerate(items, 1):
            line = f"{index}. {_part_name(_without_phone(item.name, phone), language, inquiry.language)}"
            if item.part_number:
                line += f", {_('part number')}: {item.part_number}"
            lines.append(line + " — " + _("%(n)s pcs") % {"n": item.quantity})
        lines += ["", _("Please specify: original or analog, brand, part number, price for 1 pc, weight and lead time.")]
        return "\n".join(lines)


def supplier_texts(inquiry, items) -> list[dict]:
    return [{"code": code, "label": label, "text": supplier_text(inquiry, items, code)} for code, label in LANGUAGES]
