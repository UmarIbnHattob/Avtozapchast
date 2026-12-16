"""Shaxsiy ma'lumotni matndan olib tashlash (AI'ga yuborishdan oldin majburiy, docs/10 §7.5).

Olib tashlanadi: telefon, email, Telegram @username va t.me havolalari, boshqa havolalar, karta raqami, VIN,
"Ism: ..." kabi yorliqdagi ismlar va chaqiruvchi bergan aniq qiymatlar (mijoz ismi, telefoni, VIN).
Qism raqamlari (masalan, Bosch 0986494123) telefon deb o'chirilmasligi uchun telefon andozalari ehtiyotkor:
"+" bilan boshlanadigan, 998 bilan boshlanadigan 12 xonali yoki "tel:" kabi kalit so'zdan keyingi raqamlar.
"""

import re

from apps.core.utils import is_standard_vin

PLACEHOLDERS = {
    "email": "[email]",
    "link": "[link]",
    "username": "[username]",
    "card": "[card]",
    "phone": "[phone]",
    "vin": "[VIN]",
    "name": "[name]",
}

_EMAIL = re.compile(r"[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_TG_LINK = re.compile(r"(?:https?://)?(?:t|telegram)\.me/[\w+/-]+", re.IGNORECASE)
_URL = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_USERNAME = re.compile(r"(?<![\w@])@[A-Za-z][A-Za-z0-9_]{3,31}\b")
# 16 (13–19) raqamli karta: 4 talik guruhlar (bo'shliq/chiziqcha) yoki yaxlit
_CARD = re.compile(r"(?<![\d-])\d{4}([ -]?)\d{4}\1\d{4}\1\d{1,7}(?![\d-])")
# "+" bilan boshlanadigan xalqaro raqam: +998 90 123-45-67, +7 (999) 123 45 67, +971501234567
_PHONE_PLUS = re.compile(r"\+[ \t]?\d[\d \t().-]{7,18}\d")
_PHONE_998 = re.compile(r"(?<!\d)998\d{9}(?!\d)")
# Mahalliy formatli raqam: (90) 123-45-67, 90 123 45 67 — faqat O'zbekiston operator kodlari bilan
# (Mercedes "A 000 420 30 20" kabi qism raqamlari telefon deb o'chirilmasin)
_PHONE_LOCAL = re.compile(
    r"(?<![\w-])\(?(?:20|33|50|55|61|62|65|66|67|69|71|73|74|75|76|77|78|79|88|90|91|93|94|95|97|98|99)\)?"
    r"[ \t-]?\d{3}[ \t-]\d{2}[ \t-]\d{2}(?![\w-])"
)
# Kalit so'zdan keyingi raqam: тел 901234567, WhatsApp: 0501234567 ("номер" emas — u qism raqami uchun ham)
_PHONE_KEYWORD = re.compile(
    r"(?P<label>\b(?:tel|тел|phone|телефон|моб|mob|raqamim|whats ?app|ватсап|вотсап|wa|viber|вайбер)\b\.?:?[ \t]*)"
    r"(?P<value>\+?\d[\d \t().-]{6,18}\d)",
    re.IGNORECASE,
)
# "Ism: Alisher", "Имя: Иван Петров", "Client: John Smith" — yorliqdan keyingi 1–3 so'z
_NAME_LABEL = re.compile(
    r"(?P<label>\b(?:ism(?:i)?|имя|исм|name|client|customer|клиент|mijoz|покупатель|получатель|"
    r"контакт|contact|fio|фио)\b[ \t]*[:\-–—][ \t]*)"
    r"(?P<value>[^\W\d_][^\W\d_'’ʻ.-]*(?:[ \t]+[^\W\d_][^\W\d_'’ʻ.-]*){0,2})",
    re.IGNORECASE,
)
_VIN_TOKEN = re.compile(r"\b[A-HJ-NPR-Z0-9]{17}\b", re.IGNORECASE)


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def _sub_card(match) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    if 13 <= len(digits) <= 19 and (_luhn_ok(digits) or digits.startswith(("8600", "9860"))):
        return PLACEHOLDERS["card"]
    return match.group(0)


def scrub_personal_data(text: str, known_values=()) -> tuple[str, list[str]]:
    """Matndan shaxsiy ma'lumotni olib tashlaydi. Qaytaradi: (tozalangan matn, topilgan turlar ro'yxati).

    `known_values` — aniq ma'lum qiymatlar (mijoz ismi, telefoni, VIN): ular katta-kichik harfdan qat'i nazar
    o'chiriladi. Telefon uchun raqamlar ketma-ketligi ham tekshiriladi (bo'shliq/chiziqchalar bilan yozilgan bo'lsa).
    """
    if not text:
        return "", []
    found: list[str] = []

    def mark(kind):
        if kind not in found:
            found.append(kind)

    def replace(pattern, kind, value, repl=None):
        def _sub(match):
            result = repl(match) if repl else PLACEHOLDERS[kind]
            if result != match.group(0):
                mark(kind)
            return result

        return pattern.sub(_sub, value)

    for raw in known_values or ():
        raw = (raw or "").strip()
        if len(raw) < 3:
            continue
        digits = re.sub(r"\D", "", raw)
        if raw.startswith("+") and len(digits) >= 9:
            # Telefon: oxirgi 9 raqam istalgan ajratgichlar bilan
            tail = digits[-9:]
            pattern = re.compile(r"(?:\+?[ \t]?\d{1,3}[ \t().-]*)?" + r"[ \t().-]*".join(tail) + r"(?!\d)")
            text = replace(pattern, "phone", text)
        else:
            kind = "vin" if is_standard_vin(raw.upper()) else "name"
            text = replace(re.compile(re.escape(raw), re.IGNORECASE), kind, text)

    text = replace(_EMAIL, "email", text)
    text = replace(_TG_LINK, "username", text)
    text = replace(_URL, "link", text)
    text = replace(_USERNAME, "username", text)
    text = replace(_CARD, "card", text, repl=_sub_card)
    text = replace(
        _PHONE_KEYWORD, "phone", text, repl=lambda m: m.group("label") + PLACEHOLDERS["phone"]
    )
    text = replace(_PHONE_PLUS, "phone", text)
    text = replace(_PHONE_998, "phone", text)
    text = replace(_PHONE_LOCAL, "phone", text)
    text = replace(
        _VIN_TOKEN, "vin", text,
        repl=lambda m: PLACEHOLDERS["vin"] if (
            is_standard_vin(m.group(0).upper()) and re.search(r"[A-Za-z]", m.group(0))
            and len(re.findall(r"\d", m.group(0))) >= 4
        ) else m.group(0),
    )
    text = replace(_NAME_LABEL, "name", text, repl=lambda m: m.group("label") + PLACEHOLDERS["name"])
    return text, found
