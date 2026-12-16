"""Shaxsiy ma'lumotni matndan olib tashlash (AI'ga yuborishdan oldin majburiy, docs/10 §7.5).

Olib tashlanadi: telefon, email, Telegram @username va t.me havolalari, boshqa havolalar, karta raqami, VIN,
"Ism: ..." / "Клиент Иван Петров" kabi yorliqdagi ismlar va chaqiruvchi bergan aniq qiymatlar (mijoz ismi,
telefoni, VIN, username).

Ma'lum qiymatlar (`known_values`):
- ism: har bir so'zi (≥ 3 harf) alohida, katta-kichik harfdan qat'i nazar, lotin ↔ kirill yozuvida ham
  ("Alisher Karimov" → "Alisher aka", "Алишер", "Каримовга"); so'z oxiridagi qo'shimcha (≤ 4 harf) ham;
- telefon: oxirgi 9 raqami istalgan ko'rinishda (+998 90 123-45-67, 998901234567, 8 90 123 45 67,
  (90)1234567, 901234567);
- VIN va "@username" — aynan.

Umumiy telefon andozalari qism raqamlarini (Bosch 0986494123, Toyota 0446560320, BMW 11427953129 ...) buzmasligi
uchun ehtiyotkor: "+" bilan boshlanadigan; 998 / 971 bilan boshlanadigan; rus mobil formati (8 / 7 + 9XX,
jami 11 raqam); BAA mobil (05X XXX XXXX); qavs yoki ajratgichlar bilan yozilgan mahalliy raqam; yoki
"tel / zvonite / звоните / call ..." kabi so'zdan keyingi 9–13 raqamli son.
"""

import re

from apps.core.utils import is_standard_vin, latin_to_cyrillic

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
_PHONE_998 = re.compile(r"(?<!\d)998[ \t-]?\(?\d{2}\)?[ \t-]?\d{3}[ \t-]?\d{2}[ \t-]?\d{2}(?!\d)")
# Rossiya mobil raqami "+" siz: 8 (999) 123-45-67, 89991234567, 7 999 123 45 67 (jami 11 raqam, 9XX kod)
_PHONE_RU = re.compile(r"(?<![\w-])[78][ \t-]?\(?9\d{2}\)?[ \t-]?\d{3}[ \t-]?\d{2}[ \t-]?\d{2}(?![\w-])")
# BAA mobil raqami: 0501234567, 050 123 4567, 971501234567, 971 50 123 4567
_PHONE_UAE = re.compile(
    r"(?<![\w-])(?:971[ \t-]?|0)5[024568][ \t-]?\d{3}[ \t-]?\d{4}(?![\w-])"
)
_UZ_CODES = r"(?:20|33|50|55|61|62|65|66|67|69|71|73|74|75|76|77|78|79|88|90|91|93|94|95|97|98|99)"
# Mahalliy formatli raqam: (90) 123-45-67, 90 123 45 67, (90)1234567 — faqat O'zbekiston operator kodlari bilan
# va faqat qavs yoki kamida ikki ajratgich bo'lsa (Mercedes "A 000 420 30 20" kabi qism raqamlari, yaxlit
# yozilgan 9 xonali qism raqamlari telefon deb o'chirilmasin)
_PHONE_LOCAL = re.compile(
    rf"(?<![\w-])\(?{_UZ_CODES}\)?[ \t-]?\d{{3}}[ \t-]?\d{{2}}[ \t-]?\d{{2}}(?![\w-])"
)
# Kalit so'zdan keyingi raqam: тел 901234567, WhatsApp: 0501234567, zvonite 89991234567
# ("номер" / "nomer" yolg'iz emas — u qism raqami uchun ham ishlatiladi)
_PHONE_KEYWORD = re.compile(
    r"(?P<label>\b(?:tel|тел|phone|telefon\w*|телефон\w*|моб\w*|mob\w*|cell|raqamim|whats ?app|ватсап|вотсап|"
    r"wa|viber|вайбер|telegram|телеграм|zvoni\w*|звони\w*|pozvoni\w*|позвони\w*|call|qo['‘’ʻ`]?ng['‘’ʻ`]?iroq\w*|"
    r"aloqa|связь|svyaz|номер\s+телефона|nomer\s+telefona|telefon\s+raqam\w*)\b\.?:?[ \t]*)"
    r"(?P<value>\+?\(?\d[\d \t().-]{6,20}\d)",
    re.IGNORECASE,
)
# "Ism: Alisher", "Имя: Иван Петров", "Client: John Smith" — yorliqdan keyingi 1–3 so'z
_NAME_LABEL = re.compile(
    r"(?P<label>\b(?:ism(?:i)?|имя|исм|name|client|customer|клиент|mijoz|покупатель|получатель|"
    r"контакт|contact|fio|фио)\b[ \t]*[:\-–—][ \t]*)"
    r"(?P<value>[^\W\d_][^\W\d_'’ʻ.-]*(?:[ \t]+[^\W\d_][^\W\d_'’ʻ.-]*){0,2})",
    re.IGNORECASE,
)
# Ajratgichsiz yorliq: "Клиент Алишер Каримов просит" — faqat bosh harf bilan yozilgan 1–3 so'z
_UPPER = "A-ZА-ЯЁЎҚҒҲ"
_NAME_LABEL_BARE = re.compile(
    r"(?P<label>(?i:\b(?:client|customer|клиент|клиенту|клиента|mijoz|покупатель|получатель|контакт|contact)\b)"
    r"[ \t]+)"
    rf"(?P<value>[{_UPPER}][^\W\d_'’ʻ]+(?:[ \t]+[{_UPPER}][^\W\d_'’ʻ]+){{0,2}})"
)
_VIN_TOKEN = re.compile(r"\b[A-HJ-NPR-Z0-9]{17}\b", re.IGNORECASE)
_WORD = re.compile(r"[^\W\d_]+(?:['’ʻ‘`][^\W\d_]+)*")
_PHONE_CHARS = re.compile(r"^[+\d \t().-]+$")
_KNOWN_USERNAME = re.compile(r"^@?([A-Za-z][A-Za-z0-9_]{2,31})$")

# Ismni solishtirish uchun kirill → lotin (o'zbek va rus yozuvi)
_CYR_TO_LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i",
    "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t",
    "у": "u", "ф": "f", "х": "x", "ц": "s", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "",
    "э": "e", "ю": "yu", "я": "ya", "ў": "o", "қ": "q", "ғ": "g", "ҳ": "h",
}
# Bir ismning turli yozilishlari bitta ko'rinishga keltiriladi: Xasan / Hasan / Khasan / Хасан / Ҳасан,
# Jamshid / Djamshid / Джамшид
_FOLD_RULES = (("dzh", "j"), ("dj", "j"), ("kh", "x"), ("h", "x"), ("q", "k"), ("w", "v"), ("ts", "s"),
               ("yo", "e"), ("ye", "e"), ("iy", "i"), ("y", "i"))
_NAME_SUFFIX_MAX = 4  # "Alisherga", "Karimovning" (qo'shimcha ≤ 4 harf)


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


def fold_name(word: str) -> str:
    """Ism so'zini solishtirish ko'rinishiga keltiradi (kichik harf, lotin, tutuq belgisiz)."""
    word = "".join(_CYR_TO_LAT.get(ch, ch) for ch in word.lower())
    word = re.sub(r"['’ʻ‘`]", "", word)
    for old, new in _FOLD_RULES:
        word = word.replace(old, new)
    return word


def _name_tokens(value: str) -> set[str]:
    tokens = set()
    for variant in (value, latin_to_cyrillic(value)):
        for word in _WORD.findall(variant):
            folded = fold_name(word)
            if len(folded) >= 3:
                tokens.add(folded)
    return tokens


def _is_name_word(word: str, tokens: set[str]) -> bool:
    folded = fold_name(word)
    for token in tokens:
        if folded == token:
            return True
        if len(token) >= 4 and folded.startswith(token) and len(folded) - len(token) <= _NAME_SUFFIX_MAX:
            return True
    return False


def _phone_pattern(digits: str) -> re.Pattern:
    """Ma'lum telefon: oxirgi 9 raqami istalgan ajratgichlar va istalgan prefiks (+998, 998, 8, 0) bilan."""
    tail = digits[-9:]
    return re.compile(
        r"(?<!\d)\(?(?:\+?[ \t]?\d{1,3}[ \t().-]*)?" + r"[ \t().-]*".join(tail) + r"(?!\d)"
    )


def _classify_known(values):
    """known_values → (telefon raqamlari, VIN'lar, username'lar, ism so'zlari)."""
    phones, vins, usernames, names = [], [], [], set()
    for raw in values or ():
        raw = str(raw or "").strip()
        if len(raw) < 3:
            continue
        digits = re.sub(r"\D", "", raw)
        if _PHONE_CHARS.match(raw) and len(digits) >= 9:
            phones.append(digits)
        elif is_standard_vin(raw.upper()):
            vins.append(raw)
        elif raw.startswith("@") and _KNOWN_USERNAME.match(raw):
            usernames.append(_KNOWN_USERNAME.match(raw).group(1))
        else:
            names |= _name_tokens(raw)
    return phones, vins, usernames, names


def scrub_personal_data(text: str, known_values=()) -> tuple[str, list[str]]:
    """Matndan shaxsiy ma'lumotni olib tashlaydi. Qaytaradi: (tozalangan matn, topilgan turlar ro'yxati).

    `known_values` — aniq ma'lum qiymatlar (mijoz ismi, telefoni, VIN, "@username"): ular katta-kichik harfdan,
    yozuvdan (lotin / kirill) va telefon formatidan qat'i nazar o'chiriladi.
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

    phones, vins, usernames, name_tokens = _classify_known(known_values)
    for digits in phones:
        text = replace(_phone_pattern(digits), "phone", text)
    for vin in vins:
        text = replace(re.compile(re.escape(vin), re.IGNORECASE), "vin", text)
    for username in usernames:
        text = replace(
            re.compile(r"(?<![\w@])@?" + re.escape(username) + r"(?!\w)", re.IGNORECASE), "username", text
        )

    text = replace(_EMAIL, "email", text)
    text = replace(_TG_LINK, "username", text)
    text = replace(_URL, "link", text)
    text = replace(_USERNAME, "username", text)
    text = replace(_CARD, "card", text, repl=_sub_card)

    def keyword_phone(match):
        digits = re.sub(r"\D", "", match.group("value"))
        if 9 <= len(digits) <= 13:
            return match.group("label") + PLACEHOLDERS["phone"]
        return match.group(0)

    text = replace(_PHONE_KEYWORD, "phone", text, repl=keyword_phone)
    text = replace(_PHONE_PLUS, "phone", text)
    text = replace(_PHONE_998, "phone", text)
    text = replace(_PHONE_RU, "phone", text)
    text = replace(_PHONE_UAE, "phone", text)

    def local_phone(match):
        value = match.group(0)
        formatted = "(" in value or len(re.findall(r"[ \t-]", value)) >= 2
        return PLACEHOLDERS["phone"] if formatted else value

    text = replace(_PHONE_LOCAL, "phone", text, repl=local_phone)
    text = replace(
        _VIN_TOKEN, "vin", text,
        repl=lambda m: PLACEHOLDERS["vin"] if (
            is_standard_vin(m.group(0).upper()) and re.search(r"[A-Za-z]", m.group(0))
            and len(re.findall(r"\d", m.group(0))) >= 4
        ) else m.group(0),
    )
    if name_tokens:
        text = replace(
            _WORD, "name", text,
            repl=lambda m: PLACEHOLDERS["name"] if _is_name_word(m.group(0), name_tokens) else m.group(0),
        )
    text = replace(_NAME_LABEL, "name", text, repl=lambda m: m.group("label") + PLACEHOLDERS["name"])
    text = replace(_NAME_LABEL_BARE, "name", text, repl=lambda m: m.group("label") + PLACEHOLDERS["name"])
    return text, found


def find_personal_data(text: str, known_values=()) -> list[str]:
    """Oxirgi himoya (AI'ga yuborishdan oldin): matnda hali shaxsiy ma'lumot qolganmi — qolgan turlar ro'yxati.

    Matn qayta tozalanadi: tozalash o'zgarmas (idempotent), shuning uchun allaqachon tozalangan matnda
    natija bo'sh bo'ladi; bo'sh bo'lmasa — matn tozalanmasdan yuborilmoqchi."""
    _cleaned, found = scrub_personal_data(text or "", known_values)
    return found
