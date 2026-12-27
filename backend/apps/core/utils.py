"""Umumiy yordamchi funksiyalar.

Muhim: qism raqamini tozalash funksiyasi faqat shu yerda (CLAUDE.md: "Raqamni tozalash funksiyasi bitta joyda bo'lsin").
"""

import datetime as dt
import re
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal, InvalidOperation

# --- Qism raqami ---------------------------------------------------------------

_PART_NUMBER_JUNK = re.compile(r"[^0-9A-ZА-ЯЁ]", re.UNICODE)


def clean_part_number(value: str | None) -> str:
    """Qism raqamini qidiruv uchun tozalaydi: bo'shliq, chiziqcha, nuqta, slash va boshqa belgilar
    olib tashlanadi, harflar katta qilinadi. Misol: "04465-60320" → "0446560320"."""
    if not value:
        return ""
    return _PART_NUMBER_JUNK.sub("", value.upper())


# --- VIN / kuzov raqami -------------------------------------------------------------

_VIN_ALLOWED = re.compile(r"^[A-Z0-9\-]{5,20}$")


def normalize_vin(value: str | None) -> str:
    """VIN yoki kuzov (frame) raqamini katta harfga o'tkazadi va bo'shliqlarni olib tashlaydi.
    Yaponiya ichki bozori avtomobillarida VIN o'rniga kuzov raqami bo'ladi (masalan, GRS200-1234567)."""
    if not value:
        return ""
    return re.sub(r"\s+", "", value.upper())


def is_valid_vin(value: str) -> bool:
    return bool(_VIN_ALLOWED.match(value))


def is_standard_vin(value: str) -> bool:
    """17 belgili standart VIN (I, O, Q harflarisiz)."""
    return len(value) == 17 and value.isalnum() and not set(value) & {"I", "O", "Q"}


# --- Telefon ------------------------------------------------------------------------


def normalize_phone(value: str | None) -> str:
    """Telefon raqamini +998XXXXXXXXX ko'rinishiga keltiradi. Noto'g'ri bo'lsa bo'sh satr qaytaradi.

    Qabul qilinadi: 9 xonali mahalliy raqam, 998 bilan boshlanadigan 12 xonali raqam,
    yoki + bilan yozilgan 10–15 xonali xalqaro raqam.
    """
    if not value:
        return ""
    raw = value.strip()
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 9:
        return "+998" + digits
    if len(digits) == 12 and digits.startswith("998"):
        return "+" + digits
    if raw.startswith("+") and 10 <= len(digits) <= 15 and not digits.startswith("998"):
        return "+" + digits
    return ""


def clean_social_username(value: str | None) -> str:
    """"@nom", "https://t.me/nom", "instagram.com/nom/?igsh=..." → "nom" (saytda havola o'zi yig'iladi)."""
    value = re.sub(r"^(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|instagram\.com)/", "", (value or "").strip(), flags=re.I)
    value = re.split(r"[/?#]", value, maxsplit=1)[0].strip().lstrip("@").strip()
    if re.fullmatch(r"\+?\d[\d\s()-]{7,}", value):  # username o'rniga telefon: t.me/+998901234567 ham ishlaydi
        return "+" + re.sub(r"\D", "", value)
    return value


def social_handle(value: str | None) -> str:
    """Ko'rsatish uchun: "nom" → "@nom", telefon raqami — "@" siz."""
    value = value or ""
    return value if not value or value.startswith("+") else f"@{value}"


def is_uzbek_phone(phone: str) -> bool:
    return phone.startswith("+998") and len(phone) == 13


def mask_phone(phone: str) -> str:
    """+998 90 *** ** 67 — xabarlarda to'liq raqamni ko'rsatmaslik uchun."""
    if len(phone) < 6:
        return phone
    return phone[:6] + " *** ** " + phone[-2:]


# --- Pul ---------------------------------------------------------------------------


def percent_of(amount: int, percent) -> int:
    """Summadan foiz: so'mda butun songa yaxlitlanadi (0,5 va undan yuqori — yuqoriga)."""
    value = Decimal(int(amount)) * Decimal(str(percent)) / Decimal(100)
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def round_up_to(amount, step: int) -> int:
    """Summani `step` so'mga yuqoriga yaxlitlaydi (masalan, 1000 so'mga)."""
    value = Decimal(str(amount))
    if step <= 1:
        return int(value.quantize(Decimal(1), rounding=ROUND_CEILING))
    return int((value / step).quantize(Decimal(1), rounding=ROUND_CEILING)) * step


def format_amount(amount) -> str:
    """1234567 → "1 234 567" (ajralmas bo'shliq bilan)."""
    if amount is None or amount == "":
        return ""
    try:
        number = int(amount)
    except (TypeError, ValueError):
        return str(amount)
    sign = "-" if number < 0 else ""
    return sign + f"{abs(number):,}".replace(",", " ")


def format_decimal(value, max_places: int = 4) -> str:
    """Kurs va boshqa kasr sonlar: Decimal('12650.00') → "12 650", Decimal('12650.50') → "12 650.5".
    Hech qachon eksponentli ko'rinish (1.265E+4) yo'q; minglik — ajralmas bo'shliq, kasr — nuqta, oxirgi nollarsiz."""
    if value is None or value == "":
        return ""
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return str(value)
    if not number.is_finite():
        return str(value)
    number = number.quantize(Decimal(1).scaleb(-max_places), rounding=ROUND_HALF_UP)
    text = f"{abs(number):f}"
    whole, _sep, frac = text.partition(".")
    frac = frac.rstrip("0")
    sign = "-" if number < 0 else ""
    return sign + f"{int(whole):,}".replace(",", "\u00a0") + (f".{frac}" if frac else "")


# --- Ish kunlari --------------------------------------------------------------------


def is_business_day(day: dt.date, holidays: set, saturday_is_workday: bool) -> bool:
    if day in holidays:
        return False
    weekday = day.weekday()  # 0 = dushanba
    if weekday == 6:
        return False
    if weekday == 5:
        return saturday_is_workday
    return True


def add_business_days(start: dt.date, days: int, holidays: set, saturday_is_workday: bool) -> dt.date:
    """`start` kunidan keyingi `days`-ish kunini qaytaradi. `start` kunining o'zi hisobga kirmaydi."""
    current = start
    counted = 0
    while counted < days:
        current += dt.timedelta(days=1)
        if is_business_day(current, holidays, saturday_is_workday):
            counted += 1
    return current


# --- Lotin → kirill (o'zbek) ---------------------------------------------------------

_APOSTROPHES = "'’‘ʻʼ`"
_MULTI = [
    ("o" + a, "ў") for a in _APOSTROPHES
] + [("g" + a, "ғ") for a in _APOSTROPHES] + [
    ("sh", "ш"),
    ("ch", "ч"),
    ("yo", "ё"),
    ("yu", "ю"),
    ("ya", "я"),
    ("ye", "е"),
]
_SINGLE = {
    "a": "а", "b": "б", "d": "д", "e": "е", "f": "ф", "g": "г", "h": "ҳ", "i": "и", "j": "ж",
    "k": "к", "l": "л", "m": "м", "n": "н", "o": "о", "p": "п", "q": "қ", "r": "р", "s": "с",
    "t": "т", "u": "у", "v": "в", "x": "х", "y": "й", "z": "з", "c": "ц", "w": "в",
}


# Harfma-harf qoida bilmaydigan, ehtiyot qism nomlarida ko'p uchraydigan so'zlar
_CYRILLIC_WORDS = (
    ("филтр", "фильтр"), ("силиндр", "цилиндр"), ("кондитсионер", "кондиционер"), ("ВИН", "VIN"),
)


def _fix_words(text: str) -> str:
    for wrong, right in _CYRILLIC_WORDS:
        text = text.replace(wrong, right).replace(wrong.capitalize(), right.capitalize() if right != "VIN" else right)
    return text


def latin_to_cyrillic(text: str) -> str:
    """O'zbek lotin yozuvini kirillga o'giradi (qoida bo'yicha).

    Istisnolar (ruscha o'zlashgan so'zlar, "ts" va h.k.) avtomatik to'g'ri chiqmasligi mumkin —
    menejer kerak bo'lsa tuzatadi (docs/05-texnik-arxitektura.md).
    """
    result = []
    i = 0
    n = len(text)
    while i < n:
        # "yo‘" — bu "y" + "o‘" (yo‘q → йўқ, yo‘l → йўл), "yo" + tutuq belgisi emas
        if text[i : i + 2].lower() == "yo" and text[i + 2 : i + 3] and text[i + 2] in _APOSTROPHES:
            result.append("Й" if text[i].isupper() else "й")
            i += 1
            continue
        chunk2 = text[i : i + 2]
        low2 = chunk2.lower()
        matched = False
        for latin, cyr in _MULTI:
            if low2 == latin:
                out = cyr.upper() if chunk2[0].isupper() else cyr
                # "ye" so'z boshida ham "е" bo'ladi; qolgan holatlar ham "е"
                result.append(out)
                i += 2
                matched = True
                break
        if matched:
            continue
        ch = text[i]
        low = ch.lower()
        if low in _APOSTROPHES:
            # tutuq belgisi (masalan, ma'no) → ъ, faqat harflar orasida
            prev = text[i - 1] if i > 0 else ""
            nxt = text[i + 1] if i + 1 < n else ""
            result.append("ъ" if prev.isalpha() and nxt.isalpha() else ch)
            i += 1
            continue
        if low == "e":
            prev = text[i - 1] if i > 0 else ""
            # so'z boshida "e" → "э"
            cyr = "э" if not prev.isalpha() else "е"
            result.append(cyr.upper() if ch.isupper() else cyr)
            i += 1
            continue
        if low in _SINGLE:
            cyr = _SINGLE[low]
            result.append(cyr.upper() if ch.isupper() else cyr)
        else:
            result.append(ch)
        i += 1
    return _fix_words("".join(result))


# --- Fayllar --------------------------------------------------------------------------


def private_storage():
    """Mijozlarning shaxsiy rasmlari uchun yopiq saqlash joyi (ochiq /media/ orqali berilmaydi)."""
    from django.core.files.storage import storages

    return storages["private"]


class PrivateUploadPath:
    """Fayl nomi tasodifiy UUID bo'ladi — asl nom (shaxsiy ma'lumot bo'lishi mumkin) saqlanmaydi."""

    def __init__(self, folder: str):
        self.folder = folder

    def __call__(self, instance, filename):
        import uuid
        from pathlib import PurePath

        ext = PurePath(filename).suffix.lower()[:6] or ".jpg"
        return f"{self.folder}/{dt.date.today():%Y/%m}/{uuid.uuid4().hex}{ext}"

    def __eq__(self, other):
        return isinstance(other, PrivateUploadPath) and other.folder == self.folder

    def deconstruct(self):
        return ("apps.core.utils.PrivateUploadPath", (self.folder,), {})


def validate_image_size(file):
    from django.conf import settings
    from django.core.exceptions import ValidationError
    from django.utils.translation import gettext as _

    limit = settings.UPLOAD_MAX_IMAGE_MB * 1024 * 1024
    if file and getattr(file, "size", 0) > limit:
        raise ValidationError(_("The image is too large. Maximum %(mb)s MB.") % {"mb": settings.UPLOAD_MAX_IMAGE_MB})
