"""Yetkazib beruvchi xabarini qoida (regex + lug'at) asosida ajratish. Bepul, AI'siz, doim ishlaydi.

Kirish: menejer joylagan matn (rus / ingliz / o'zbek, aralash). Chiqish: nomzodlar ro'yxati — har bir qism raqami
uchun alohida: raqam, brend, narx, valyuta, soni, muddat, holat (original / analog / b/u), davlat belgisi,
izoh va har bir maydon uchun ishonch darajasi (0..1). Hech narsa saqlanmaydi — menejer nomzodni tanlab,
variant shaklini to'ldiradi va o'zi tekshirib saqlaydi.

Qism kaliti `brand + number_clean`: raqam faqat `apps.core.utils.clean_part_number` orqali tozalanadi.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from apps.core.utils import clean_part_number

# --- Lug'atlar -----------------------------------------------------------------------------

# Brend → (ko'rinadigan nom, original ishlab chiqaruvchimi). Kalitlar: muqobil yozilishlar (kirill ham).
# Bazadagi `catalog.Brand` jadvali ham qo'shiladi (u ustun turadi).
OEM_BRANDS = {
    "Toyota": ["toyota", "тойота", "тоёта"],
    "Lexus": ["lexus", "лексус"],
    "Nissan": ["nissan", "ниссан"],
    "Infiniti": ["infiniti", "инфинити"],
    "Honda": ["honda", "хонда"],
    "Acura": ["acura"],
    "Mitsubishi": ["mitsubishi", "mitsubisi", "мицубиси", "митсубиси", "мицубиши", "митсубиши"],
    "Mazda": ["mazda", "мазда"],
    "Subaru": ["subaru", "субару"],
    "Suzuki": ["suzuki", "сузуки"],
    "Isuzu": ["isuzu", "исузу"],
    "Hino": ["hino"],
    "Hyundai": ["hyundai", "hyunday", "hundai", "хендай", "хёндай", "хундай", "хюндай"],
    "Kia": ["kia", "киа"],
    "Mobis": ["mobis", "мобис"],
    "Genesis": ["genesis"],
    "SsangYong": ["ssangyong", "ssang yong", "санг йонг"],
    "Chevrolet": ["chevrolet", "chevy", "шевроле"],
    "GM": ["GM"],
    "Daewoo": ["daewoo", "дэу", "деу"],
    "Ford": ["ford", "форд"],
    "Mercedes-Benz": ["mercedes-benz", "mercedes benz", "mercedes", "мерседес", "MB"],
    "BMW": ["BMW", "бмв"],
    "Audi": ["audi", "ауди"],
    "Volkswagen": ["volkswagen", "фольксваген", "VW"],
    "VAG": ["VAG"],
    "Skoda": ["skoda", "škoda", "шкода"],
    "Porsche": ["porsche", "порше"],
    "Land Rover": ["land rover", "landrover", "ленд ровер", "лэнд ровер"],
    "Jaguar": ["jaguar", "ягуар"],
    "Volvo": ["volvo", "вольво"],
    "Renault": ["renault", "рено"],
    "Peugeot": ["peugeot", "пежо"],
    "Citroen": ["citroen", "citroën", "ситроен"],
    "Opel": ["opel", "опель"],
    "Fiat": ["fiat", "фиат"],
    "Chery": ["chery", "чери"],
    "Geely": ["geely", "джили"],
    "BYD": ["BYD"],
    "Haval": ["haval", "хавал"],
    "Great Wall": ["great wall"],
    "Changan": ["changan", "чанган"],
    "JAC": ["JAC"],
    "Lada": ["lada", "лада", "ВАЗ"],
    "Jeep": ["jeep", "джип"],
    "Dodge": ["dodge", "додж"],
    "Chrysler": ["chrysler"],
    "Cadillac": ["cadillac", "кадиллак"],
    "Tesla": ["tesla", "тесла"],
    "Mopar": ["mopar"],
    "Motorcraft": ["motorcraft"],
    "ACDelco": ["acdelco", "ac delco"],
}

AFTERMARKET_BRANDS = {
    "Bosch": ["bosch", "бош"],
    "Denso": ["denso", "денсо"],
    "KYB": ["KYB", "kayaba", "каяба"],
    "Monroe": ["monroe"],
    "Sachs": ["sachs", "закс"],
    "Bilstein": ["bilstein"],
    "Mann-Filter": ["mann-filter", "mann filter", "MANN", "Mann"],
    "Mahle": ["mahle", "махле"],
    "Knecht": ["knecht"],
    "Hengst": ["hengst"],
    "Filtron": ["filtron"],
    "Sakura": ["sakura"],
    "VIC": ["VIC"],
    "NGK": ["NGK"],
    "Champion": ["champion"],
    "Beru": ["beru"],
    "Valeo": ["valeo", "валео"],
    "Febi": ["febi", "febi bilstein"],
    "Lemförder": ["lemförder", "lemforder", "лемфордер"],
    "TRW": ["TRW"],
    "ATE": ["ATE"],
    "Brembo": ["brembo", "брембо"],
    "Zimmermann": ["zimmermann"],
    "Textar": ["textar"],
    "Ferodo": ["ferodo"],
    "Akebono": ["akebono"],
    "Nisshinbo": ["nisshinbo"],
    "Advics": ["advics"],
    "Aisin": ["aisin", "айсин"],
    "Exedy": ["exedy"],
    "LuK": ["LuK", "LUK"],
    "Gates": ["gates"],
    "Dayco": ["dayco"],
    "Contitech": ["contitech"],
    "Continental": ["continental"],
    "SKF": ["SKF"],
    "NTN": ["NTN"],
    "NSK": ["NSK"],
    "Koyo": ["koyo"],
    "Hella": ["hella", "хелла"],
    "Delphi": ["delphi"],
    "Pierburg": ["pierburg"],
    "Mando": ["mando", "мандо"],
    "Sangsin": ["sangsin"],
    "CTR": ["CTR"],
    "GMB": ["GMB"],
    "Tokico": ["tokico"],
    "Meyle": ["meyle"],
    "Ruville": ["ruville"],
    "Swag": ["swag"],
    "Corteco": ["corteco"],
    "Elring": ["elring"],
    "Victor Reinz": ["victor reinz", "reinz"],
    "Masuma": ["masuma", "масума"],
    "Febest": ["febest"],
    "Japanparts": ["japanparts", "japan parts"],
    "Ashika": ["ashika"],
    "Blue Print": ["blue print", "blueprint"],
    "Nipparts": ["nipparts"],
    "Parts-Mall": ["parts-mall", "partsmall", "parts mall"],
    "Kavo": ["kavo"],
    "Hanon": ["hanon", "halla"],
    "Moog": ["moog"],
    "Dorman": ["dorman"],
    "Kashiyama": ["kashiyama"],
    "Jikiu": ["jikiu"],
}

# --- Valyutalar ------------------------------------------------------------------------------

_L = r"a-zA-Zа-яА-ЯёЁўЎқҚғҒҳҲ"  # harflar (so'z chegarasi uchun)

# (valyuta kodi, andoza). Uzunroq andozalar oldin. ¥ — standart holatda CNY (asosiy yo'nalish Xitoy).
CURRENCY_TOKENS = [
    ("USD", r"us\$|usd|\$|dollar(?:s|lar)?|dollor|доллар(?:ов|а|ы|ах)?|долл?\.?|у\.\s?е\.?"),
    ("AED", r"aed|dirhams?|dirham|дирхам(?:ов|а|ы|ах)?|dhs?|дрх"),
    ("CNY", r"cny|rmb|yuan|юан(?:ей|я|ь|и|ях)?|¥|￥|元"),
    ("JPY", r"jpy|yen|иен(?:а|ы)?|йен(?:а|ы)?"),
    ("RUB", r"₽|rub(?:les?|l)?|руб(?:лей|ля|ль|лях)?\.?|р\.(?!\s?д)|р(?![.])"),
    ("EUR", r"€|eur(?:os?)?|евро"),
    ("KRW", r"₩|krw|won|вон"),
    ("UZS", r"so['‘’ʻ`]?m|сўм|сум|uzs|sum"),
]
_CURRENCY_FULL = [(code, re.compile(rf"(?:{pattern})", re.IGNORECASE)) for code, pattern in CURRENCY_TOKENS]
_CUR_ALT = "|".join(pattern for _code, pattern in CURRENCY_TOKENS)
# So'z ko'rinishidagi valyutadan keyin harf kelmasin ("sum" ≠ "summa"), belgilardan keyin esa farqi yo'q
_CUR = rf"(?:{_CUR_ALT})(?<=[$¥￥元₽€₩.])|(?:{_CUR_ALT})(?![{_L}])"

# Son: "1 250", "1,250.00", "1.250", "85.50", "85,5", "85"
_NUM = (
    r"(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d{1,2})?"
    r"|\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?"
    r"|\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?"
    r"|\d+(?:[.,]\d{1,2})?)"
)
_MULT = r"(?:k|к|тыс\.?|ming|mln|млн)(?![{L}])".replace("{L}", _L)

PRICE_RE = re.compile(
    rf"(?:(?<![{_L}])(?P<pcur>{_CUR})\s?(?P<pnum>{_NUM})(?!\d)(?:\s?(?P<pmul>{_MULT}))?)"
    rf"|(?:(?<![\w.,])(?P<snum>{_NUM})(?!\d)\s?(?:(?P<smul>{_MULT})\s?)?(?P<scur>{_CUR}))",
    re.IGNORECASE,
)
PRICE_KEYWORD_RE = re.compile(
    rf"(?<![{_L}])(?:цена|цены|стоимость|price|narx(?:i)?|нарх(?:и)?|cost|прайс)\s*[:=\-–—]?\s*"
    rf"(?P<num>{_NUM})(?![\d{_L}$¥₽€])",
    re.IGNORECASE,
)
# Narx emas: yetkazish, og'irlik va h.k. uchun summa (nomzod narxi sifatida olinmaydi)
_NOT_PART_PRICE = re.compile(
    r"(?:доставк\w*|delivery|shipping|dostavka|yetkazish|cargo|карго|вес|weight|og['‘’ʻ]?irlik|total|итого|jami)"
    r"\s*[:=\-–—]?\s*$",
    re.IGNORECASE,
)
GLOBAL_CURRENCY_RE = re.compile(
    r"(?<![\w$])(usd|aed|cny|rmb|rub|eur|uzs|доллар\w*|dollar\w*|дирхам\w*|dirham\w*|юан\w*|yuan|рубл\w*|евро)"
    rf"(?![{_L}])",
    re.IGNORECASE,
)

# --- Muddat, soni, holat, davlat ----------------------------------------------------------------

_DAY = (
    r"(?:business\s+days?|working\s+days?|рабочих\s+дн(?:ей|я)|раб\.?\s?дн(?:ей|я)?|ish\s+kun(?:i)?|"
    r"days?|дн(?:ей|я)?\.?|день|kun(?:i|ga|da)?|кун(?:и|га)?|р\.?\s?д\.?|"
    # Lotin yozuvidagi ruscha (chatlarda ko'p): "7-10 dney", "5 dnei", "1 den", "3 dnya"
    r"dn(?:ey|ei|ej|ya|ia|ja)|den|d)"
)
_WEEK = r"(?:weeks?|wks?|недел(?:ь|и|я|ю)|нед\.?|nedel(?:i|ya|ia|ja|yu|iu|ju|['’ь])?|ned\.?|hafta|ҳафта|хафта)"
_MONTH = r"(?:months?|месяц(?:а|ев)?|мес\.?|mesyats(?:a|ev)?|oy)"
_RANGE = r"(?P<a>\d{1,3})\s?(?:-|–|—|to|до|dan|\.\.)\s?(?P<b>\d{1,3})"
LEAD_RANGE_RE = re.compile(
    rf"(?<![\w.,-]){_RANGE}\s?(?:(?P<day>{_DAY})|(?P<week>{_WEEK})|(?P<month>{_MONTH}))(?![{_L}])",
    re.IGNORECASE,
)
LEAD_SINGLE_RE = re.compile(
    rf"(?<![\w.,-])(?P<a>\d{{1,3}})\s?(?:(?P<day>{_DAY})|(?P<week>{_WEEK})|(?P<month>{_MONTH}))(?![{_L}])",
    re.IGNORECASE,
)
LEAD_KEYWORD_RE = re.compile(
    rf"(?<![\w])(?:срок(?:\s+поставки)?|srok(?:\s+postavki)?|lead\s*time|eta|muddat(?:i)?|муддат(?:и)?|"
    rf"delivery\s+time)\s*[:\-–—]?\s*"
    rf"(?:{_RANGE}|(?P<single>\d{{1,3}}))(?![\d.,])",
    re.IGNORECASE,
)
QTY_RE = re.compile(
    rf"(?<![\w.,])(?P<n>\d{{1,4}})\s?(?:шт(?:ук[аи]?)?|pcs|pc|pieces?|dona|ta|ед|units?|компл(?:ект)?|sets?)\.?(?![{_L}])"
    rf"|(?<![\w])[xх×*]\s?(?P<x>\d{{1,3}})(?:\s?(?:pcs|pc|шт|dona|ta)\.?)?(?![\d.,{_L}])"
    rf"|(?<![\w.,])(?P<y>\d{{1,3}})\s?[xх×](?![\w])"
    rf"|(?:qty|кол-?во|soni|miqdor(?:i)?)\s*[:\-]?\s*(?P<k>\d{{1,4}})",
    re.IGNORECASE,
)
DATE_RE = re.compile(r"(?<![\w.])(?:\d{4}-\d{2}-\d{2}|\d{1,2}[./]\d{1,2}[./]\d{2,4})(?![\w.])")
PLACEHOLDER_RE = re.compile(r"\[(?:email|link|username|card|phone|VIN|name)\]")

KIND_PATTERNS = [
    # Tartib muhim: "non-OEM" analog, "OEM" original; b/u eng ustun
    ("used", re.compile(
        r"(?<![\w])(?:used|б/у|б\.у\.?|контракт\w*|contract|ishlatilgan|second[- ]?hand|разбор\w*|razbor\w*|"
        r"kontrakt\w*)(?![\w])", re.IGNORECASE)),
    ("analog", re.compile(
        r"(?<![\w])(?:analog\w*|аналог\w*|aftermarket|after-market|replacement|копия|copy|неориг\w*|"
        r"non[- ]?oem|non[- ]?original|zamenitel\w*|заменител\w*|substitute)(?![\w])", re.IGNORECASE)),
    ("original", re.compile(
        r"(?<![\w])(?:oem|orig(?:inal)?\w*|ориг\w*|genuine|asl(?:i)?|оригинал\w*|заводск\w*)(?![\w])",
        re.IGNORECASE)),
]

COUNTRY_PATTERNS = [
    ("AE", re.compile(
        r"(?<![\w])(?:dubai|dubay|дубай\w*|uae|u\.a\.e\.?|оаэ|sharjah|шарджа\w*|emirates|эмират\w*|"
        r"amirlik\w*)(?![\w])", re.IGNORECASE),
     re.compile(r"(?<![A-Za-z$])(?:DXB|SHJ|BAA)(?![A-Za-z])")),
    ("CN", re.compile(
        r"(?<![\w])(?:china|китай|китая|китае|xitoy\w*|guangzhou|гуанчжоу|shanghai|шанха\w*|yiwu|urumqi|"
        r"урумчи|beijing|пекин\w*)(?![\w])", re.IGNORECASE),
     re.compile(r"(?<![A-Za-z$])(?:CN|GZ|PRC)(?![A-Za-z])")),
    ("RU", re.compile(
        r"(?<![\w])(?:russia|россия|россии|rossiya\w*|moscow|москва|москве|мск|msk)(?![\w])", re.IGNORECASE),
     re.compile(r"(?<![A-Za-zА-Яа-я$])(?:RU|РФ|RF)(?![A-Za-zА-Яа-я])")),
    ("KR", re.compile(r"(?<![\w])(?:korea|корея|корее|кореи|koreya\w*)(?![\w])", re.IGNORECASE),
     re.compile(r"(?<![A-Za-z$])KR(?![A-Za-z])")),
    ("JP", re.compile(r"(?<![\w])(?:japan|япония|японии|yaponiya\w*)(?![\w])", re.IGNORECASE),
     re.compile(r"(?<![A-Za-z$])JP(?![A-Za-z])")),
    ("DE", re.compile(r"(?<![\w])(?:germany|германия|германии|germaniya\w*)(?![\w])", re.IGNORECASE),
     re.compile(r"(?<![A-Za-z$])DE(?![A-Za-z])")),
    ("TR", re.compile(r"(?<![\w])(?:turkey|türkiye|турция|турции|turkiya\w*)(?![\w])", re.IGNORECASE),
     re.compile(r"(?<![A-Za-z$])TR(?![A-Za-z])")),
    ("US", re.compile(r"(?<![\w])(?:usa|сша|america|америк\w*|aqsh)(?![\w])", re.IGNORECASE),
     re.compile(r"(?<![A-Za-z$])US(?![A-Za-z$])")),
]
# Izohdan olib tashlanadigan "bo'sh" so'zlar
NOTE_STOPWORDS_RE = re.compile(
    r"(?<![\w])(?:price|prices|for|from|each|per|pc|цена|цены|стоимость|за|по|срок|поставки|srok|postavki|из|с|от|"
    r"narx(?:i)?|нарх(?:и)?|muddat(?:i)?|dan|lead\s*time|eta|delivery|time|в|in|и|and|va|the|is|номер|"
    r"number|part|no|nr|№|каждый|each)(?![\w])",
    re.IGNORECASE,
)
STOCK_RE = re.compile(
    r"(?<![\w])(?:в наличии|in stock|stock|mavjud|наличие|на складе|omborda bor|bor)(?![\w])", re.IGNORECASE
)

# --- Qism raqami ---------------------------------------------------------------------------------

_PN_SPECIAL = [
    re.compile(r"(?<![\w-])\d\s\d{3}\s\d{3}\s\d{3}(?![\w-])"),  # Bosch: 0 986 494 123
    re.compile(r"(?<![\w-])[AN]\s?\d{3}\s?\d{3}\s?\d{2}\s?\d{2}(?:\s?\d{2})?(?![\w-])"),  # Mercedes
    re.compile(r"(?<![\w-])\d[A-Z0-9]{2}\s\d{3}\s\d{3}(?:\s?[A-Z]{1,3})?(?![\w-])"),  # VAG: 1K0 615 301 AA
]
_PN_GENERAL = re.compile(
    r"(?<![\w\-./])[A-Z0-9А-ЯЁ](?:[A-Z0-9А-ЯЁ]|[-./](?=[A-Z0-9А-ЯЁ])){3,30}(?![\w])", re.IGNORECASE
)
_PN_FOR_WORDS = re.compile(r"(?:for|для|на|под|fits?|to)\s*[:\-]?\s*$", re.IGNORECASE)
_PN_AFTER_WORDS = re.compile(r"^\s*(?:uchun|учун|ga|га)(?![\w])", re.IGNORECASE)

# Ishonch: nomzod "yaxshi" deb hisoblanadigan chegara (pastroq bo'lsa — AI yordami kerak bo'lishi mumkin)
CONFIDENCE_THRESHOLD = 0.6
FIELD_WEIGHTS = {"part_number": 0.35, "price": 0.35, "brand": 0.1, "lead_time": 0.1, "kind": 0.1}
MAX_CANDIDATES = 30


@dataclass
class Candidate:
    """Bitta qism bo'yicha taklif (menejer tekshiradi)."""

    part_number: str = ""
    part_number_clean: str = ""
    brand: str = ""
    price: Decimal | None = None
    currency: str = ""
    quantity: int | None = None
    lead_time_min: int | None = None
    lead_time_max: int | None = None
    kind: str = ""  # Quote.Kind: original / analog / used
    country: str = ""  # suppliers.Country kodi
    notes: list[str] = field(default_factory=list)
    source: str = ""  # nomzod olingan matn bo'lagi
    confidence: dict = field(default_factory=dict)
    suspicious: bool = False  # AI natijasi tekshiruvdan to'liq o'tmagan

    @property
    def overall(self) -> float:
        total = sum(FIELD_WEIGHTS[name] * self.confidence.get(name, 0.0) for name in FIELD_WEIGHTS)
        return round(min(total, 1.0), 2)

    @property
    def confidence_level(self) -> str:
        score = self.overall
        if score >= 0.8:
            return "high"
        if score >= CONFIDENCE_THRESHOLD:
            return "medium"
        return "low"

    @property
    def is_complete(self) -> bool:
        return bool(self.part_number and self.price is not None)

    def to_dict(self) -> dict:
        return {
            "part_number": self.part_number,
            "brand": self.brand,
            "price": str(self.price) if self.price is not None else None,
            "currency": self.currency,
            "quantity": self.quantity,
            "lead_time_min": self.lead_time_min,
            "lead_time_max": self.lead_time_max,
            "kind": self.kind,
            "country": self.country,
            "notes": list(self.notes),
            "source": self.source,
            "confidence": dict(self.confidence),
            "suspicious": self.suspicious,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Candidate":
        price = data.get("price")
        try:
            price = Decimal(str(price)) if price not in (None, "") else None
        except InvalidOperation:
            price = None
        number = data.get("part_number") or ""
        return cls(
            part_number=number,
            part_number_clean=clean_part_number(number),
            brand=data.get("brand") or "",
            price=price,
            currency=data.get("currency") or "",
            quantity=data.get("quantity"),
            lead_time_min=data.get("lead_time_min"),
            lead_time_max=data.get("lead_time_max"),
            kind=data.get("kind") or "",
            country=data.get("country") or "",
            notes=list(data.get("notes") or []),
            source=data.get("source") or "",
            confidence=dict(data.get("confidence") or {}),
            suspicious=bool(data.get("suspicious")),
        )

    def form_values(self, prefix: str) -> dict:
        """Variant shakli (`QuoteForm`) maydonlari: {"q12-part_number": "...", ...}. Faqat topilgan maydonlar.

        Izoh (`note`) to'ldirilmaydi: u mijozga ko'rinadi, yetkazib beruvchi haqidagi ma'lumot (davlat, ombor)
        mijozga ketib qolmasligi kerak. Izohlar menejerga nomzod kartasida ko'rsatiladi.
        """
        from apps.inquiries.models import Quote
        from apps.suppliers.models import Currency

        values = {}
        if self.part_number:
            values["part_number"] = self.part_number
        if self.brand:
            values["brand_name"] = self.brand
        if self.price is not None and self.price > 0:
            values["cost"] = format(self.price.normalize(), "f")
        if self.currency in Currency.values:
            values["currency"] = self.currency
        if self.lead_time_min and self.lead_time_max:
            values["lead_time_min"] = str(self.lead_time_min)
            values["lead_time_max"] = str(self.lead_time_max)
        if self.kind in Quote.Kind.values:
            values["kind"] = self.kind
        return {f"{prefix}-{name}": value for name, value in values.items()}


# --- Yordamchilar ------------------------------------------------------------------------------


def parse_number(raw: str) -> Decimal | None:
    """ "1 250" → 1250, "1,250.00" → 1250.00, "1.250" → 1250, "85,50" → 85.50, "85.5" → 85.5."""
    if not raw:
        return None
    value = re.sub(r"[\s\u00a0\u202f]", "", raw)
    if "," in value and "." in value:
        if value.rfind(",") > value.rfind("."):
            value = value.replace(".", "").replace(",", ".")
        else:
            value = value.replace(",", "")
    elif "," in value:
        head, _sep, tail = value.rpartition(",")
        value = value.replace(",", "") if len(tail) == 3 else head.replace(",", "") + "." + tail
    elif "." in value:
        head, _sep, tail = value.rpartition(".")
        if len(tail) == 3:
            value = value.replace(".", "")
    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    return number if number > 0 else None


def currency_code(token: str) -> str:
    token = (token or "").strip()
    for code, pattern in _CURRENCY_FULL:
        if pattern.fullmatch(token):
            return code
    return ""


def _multiplier(token: str | None) -> int:
    token = (token or "").strip().lower().rstrip(".")
    if token in ("k", "к", "тыс", "ming"):
        return 1000
    if token in ("mln", "млн"):
        return 1_000_000
    return 1


def _mask(text: str, spans) -> str:
    chars = list(text)
    for start, end in spans:
        for i in range(start, end):
            if chars[i] != "\n":
                chars[i] = " "
    return "".join(chars)


def _squeeze(text: str) -> str:
    text = re.sub(r"[\s,;:|/\\–—\-=*•·()\[\]]+", " ", text)
    return re.sub(r"\s+", " ", text).strip(" .")


# --- Brend lug'ati (bazadan ham) ----------------------------------------------------------------


@dataclass
class BrandIndex:
    pattern: re.Pattern | None
    pattern_cs: re.Pattern | None  # qisqa nomlar (KYB, TRW, MB) — faqat katta harf bilan
    names: dict  # kichik harfli muqobil → ko'rinadigan nom
    original: set  # original ishlab chiqaruvchilar (ko'rinadigan nom)
    aftermarket: set

    def find(self, text: str):
        """[(start, end, nom)]"""
        found = []
        for pattern in (self.pattern, self.pattern_cs):
            if pattern is None:
                continue
            for m in pattern.finditer(text):
                name = self.names.get(_norm_alias(m.group(0)))
                if name:
                    found.append((m.start(), m.end(), name))
        return found


def _norm_alias(alias: str) -> str:
    return re.sub(r"[\s-]+", " ", alias.strip().lower())


def _alias_regex(alias: str) -> str:
    return r"[\s-]?".join(re.escape(part) for part in re.split(r"[\s-]+", alias.strip()))


def build_brand_index(extra_brands=None) -> BrandIndex:
    """`extra_brands` — [(nom, original_mi)] (odatda bazadagi `catalog.Brand`). Bazadagi yozilish ustun turadi."""
    names, original, aftermarket = {}, set(), set()
    case_insensitive, case_sensitive = set(), set()

    def add(display, aliases, is_original):
        (original if is_original else aftermarket).add(display)
        for alias in aliases:
            key = _norm_alias(alias)
            names[key] = display
            # Qisqa nomlar va katta harfli qisqartmalar — faqat aynan shu yozilishda (inglizcha "ate" ≠ ATE)
            if alias.isupper() and len(alias) <= 4 or alias in ("Mann", "LuK"):
                case_sensitive.add(alias)
            elif len(alias) <= 3:
                case_sensitive.update({alias, alias.upper(), alias.capitalize()})
            else:
                case_insensitive.add(alias)

    for display, aliases in OEM_BRANDS.items():
        add(display, aliases, True)
    for display, aliases in AFTERMARKET_BRANDS.items():
        add(display, aliases, False)
    for name, is_original in extra_brands or ():
        name = (name or "").strip()
        if not name or name.isdigit():
            continue
        key = _norm_alias(name)
        # Bazadagi yozilish ustun: shu brendning barcha muqobillari bazadagi nomga bog'lanadi
        old = names.get(key)
        if old and old != name:
            for alias_key, display in list(names.items()):
                if display == old:
                    names[alias_key] = name
            original.discard(old)
            aftermarket.discard(old)
        add(name, [name], bool(is_original))

    def compile_alt(aliases, flags):
        if not aliases:
            return None
        alt = "|".join(_alias_regex(a) for a in sorted(aliases, key=len, reverse=True))
        return re.compile(rf"(?<![\w])(?:{alt})(?![\w])", flags)

    return BrandIndex(
        pattern=compile_alt(case_insensitive, re.IGNORECASE),
        pattern_cs=compile_alt(case_sensitive, 0),
        names=names,
        original=original,
        aftermarket=aftermarket,
    )


def default_brand_index() -> BrandIndex:
    """Bazadagi brendlar bilan (baza mavjud bo'lmasa — faqat ichki lug'at)."""
    try:
        from apps.catalog.models import Brand

        extra = list(Brand.objects.values_list("name", "is_original"))
    except Exception:  # noqa: BLE001 — masalan, migratsiyadan oldin
        extra = []
    return build_brand_index(extra)


# --- Ajratish ----------------------------------------------------------------------------------


@dataclass
class _Found:
    start: int
    end: int
    value: object
    conf: float = 1.0


def _find_prices(text: str) -> list[_Found]:
    found = []
    for m in PRICE_RE.finditer(text):
        num = m.group("pnum") or m.group("snum")
        cur = m.group("pcur") or m.group("scur")
        mul = m.group("pmul") or m.group("smul")
        amount = parse_number(num)
        code = currency_code(cur)
        if amount is None or not code:
            continue
        # "р" bitta harf — faqat son bilan yonma-yon yoki nuqta bilan ("1500р", "1500 р.")
        amount = amount * _multiplier(mul)
        before = text[max(0, m.start() - 20):m.start()]
        conf = 0.5 if _NOT_PART_PRICE.search(before) else 0.95
        found.append(_Found(m.start(), m.end(), (amount, code), conf))
    taken = [(f.start, f.end) for f in found]
    for m in PRICE_KEYWORD_RE.finditer(text):
        if any(s <= m.start("num") < e for s, e in taken):
            continue
        amount = parse_number(m.group("num"))
        if amount is not None:
            found.append(_Found(m.start(), m.end(), (amount, ""), 0.5))
    found.sort(key=lambda f: f.start)
    return found


def _days(m) -> tuple[int, int, float]:
    a = int(m.group("a"))
    b = int(m.group("b")) if "b" in m.re.groupindex and m.group("b") else a
    factor = 1
    if m.groupdict().get("week"):
        factor = 7
    elif m.groupdict().get("month"):
        factor = 30
    lo, hi = sorted((a * factor, b * factor))
    return lo, hi


def _find_lead_times(text: str) -> list[_Found]:
    found = []
    for m in LEAD_RANGE_RE.finditer(text):
        lo, hi = _days(m)
        if 0 < hi <= 365:
            found.append(_Found(m.start(), m.end(), (lo, hi), 0.9))
    taken = [(f.start, f.end) for f in found]
    for m in LEAD_SINGLE_RE.finditer(text):
        if any(s <= m.start() < e for s, e in taken):
            continue
        # "d" bitta harf — faqat son bilan yopishgan bo'lsa ("10d")
        unit = m.group("day") or ""
        if unit.lower() == "d" and m.group(0)[len(m.group("a"))] == " ":
            continue
        lo, hi = _days(m)
        if 0 < hi <= 365:
            found.append(_Found(m.start(), m.end(), (lo, hi), 0.8))
            taken.append((m.start(), m.end()))
    for m in LEAD_KEYWORD_RE.finditer(text):
        if any(s <= m.start() < e or s < m.end() <= e for s, e in taken):
            continue
        if m.group("single"):
            lo = hi = int(m.group("single"))
        else:
            lo, hi = sorted((int(m.group("a")), int(m.group("b"))))
        if 0 < hi <= 365:
            found.append(_Found(m.start(), m.end(), (lo, hi), 0.7))
    found.sort(key=lambda f: f.start)
    return found


def _find_quantities(text: str) -> list[_Found]:
    found = []
    for m in QTY_RE.finditer(text):
        raw = m.group("n") or m.group("x") or m.group("y") or m.group("k")
        n = int(raw)
        if 0 < n <= 999:
            found.append(_Found(m.start(), m.end(), n, 0.85))
    return found


def _find_kind(text: str):
    for kind, pattern in KIND_PATTERNS:
        m = pattern.search(text)
        if m:
            return _Found(m.start(), m.end(), kind, 0.9)
    return None


def _find_country(text: str):
    for code, words, codes in COUNTRY_PATTERNS:
        m = words.search(text) or codes.search(text)
        if m:
            return _Found(m.start(), m.end(), code, 0.8)
    return None


def _part_numbers(masked: str) -> list[_Found]:
    """Qism raqamlari (narx, muddat, sana va h.k. oldindan niqoblangan matnda)."""
    found: list[_Found] = []

    def overlaps(start, end):
        return any(not (end <= f.start or start >= f.end) for f in found)

    for pattern in _PN_SPECIAL:
        for m in pattern.finditer(masked):
            if not overlaps(m.start(), m.end()):
                found.append(_Found(m.start(), m.end(), m.group(0).strip(), 0.9))
    for m in _PN_GENERAL.finditer(masked):
        token = m.group(0)
        if overlaps(m.start(), m.end()):
            continue
        clean = clean_part_number(token)
        digits = sum(ch.isdigit() for ch in clean)
        letters = len(clean) - digits
        has_sep = any(ch in token for ch in "-./")
        if not 5 <= len(clean) <= 25 or digits < 3:
            continue
        if letters == 0 and not has_sep and len(clean) < 6:
            continue
        if letters == 0 and has_sep and re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?", token):
            continue  # summa ko'rinishidagi son (1.250.000)
        if letters and len(clean) == 17:
            continue  # VIN
        if letters and digits <= 3 and not has_sep:
            continue  # model yoki dvigatel kodi (LC200, GRJ200, W211)
        if has_sep and digits >= 4:
            conf = 0.95
        elif letters and digits >= 4:
            conf = 0.85
        elif letters == 0:
            conf = 0.85 if len(clean) >= 7 else 0.75
        else:
            conf = 0.6
        found.append(_Found(m.start(), m.end(), token, conf))
    found.sort(key=lambda f: f.start)
    return found


def _masked(text: str) -> str:
    """Qism raqami qidirishdan oldin: narx, muddat, soni, sana, joy belgilari niqoblanadi."""
    spans = []
    for finder in (_find_prices, _find_lead_times, _find_quantities):
        spans += [(f.start, f.end) for f in finder(text)]
    spans += [(m.start(), m.end()) for m in DATE_RE.finditer(text)]
    spans += [(m.start(), m.end()) for m in PLACEHOLDER_RE.finditer(text)]
    return _mask(text, spans)


@dataclass
class _Segment:
    text: str  # nomzod uchun matn (raqamli qator + davomi)
    pn: _Found | None  # matn ichidagi pozitsiya bilan
    head: str = ""  # qatorning raqamdan oldingi qismi (brend uchun)


def _split_line(line: str, masked: str, pns: list[_Found]) -> list[_Segment]:
    """Bir qatorda bir nechta raqam bo'lsa — ajratgich (; | , /) bo'yicha yoki raqam pozitsiyalari bo'yicha."""
    if len(pns) == 1:
        return [_Segment(line, pns[0])]
    pieces = []
    # Ajratgich faqat o'zi (atrofidagi bo'shliqsiz): niqoblangan narx bo'shliqlari bo'lakdan chiqib ketmasin
    for sep in (r";|\|", r",(?=\s)|(?<=\s)/(?=\s)|(?<=\s)(?:и|and|va)(?=\s)|(?<=\S)\.(?=\s+\S)"):
        bounds, last = [], 0
        for m in re.finditer(sep, masked):
            bounds.append((last, m.start()))
            last = m.end()
        bounds.append((last, len(line)))
        groups = [[p for p in pns if s <= p.start < e] for s, e in bounds]
        if all(len(g) <= 1 for g in groups) and sum(1 for g in groups if g) == len(pns):
            # Raqamsiz bo'laklar (masalan, "по 85$") oldingi bo'lakka qo'shiladi
            merged: list[tuple[int, int, _Found | None]] = []
            for (s, e), g in zip(bounds, groups):
                if g or not merged:
                    merged.append((s, e, g[0] if g else None))
                else:
                    ps, _pe, pp = merged[-1]
                    merged[-1] = (ps, e, pp)
            if merged and merged[0][2] is None and len(merged) > 1:
                s0, _e0, _p0 = merged.pop(0)
                s1, e1, p1 = merged[0]
                merged[0] = (s0, e1, p1)
            for s, e, p in merged:
                pieces.append(_Segment(line[s:e], _Found(p.start - s, p.end - s, p.value, p.conf)))
            return pieces
    # Ajratgich yo'q: raqam pozitsiyalari bo'yicha. Ikki raqam orasida narx bo'lsa — chegara narxdan keyin
    # ("48510-69655 оригинал 210$ и аналог KYB 341482 — 95$": "и аналог KYB" ikkinchi qismga tegishli)
    bounds = [0]
    for i in range(1, len(pns)):
        between_start, between_end = pns[i - 1].end, pns[i].start
        cut = between_end
        for price in _find_prices(line[between_start:between_end]):
            cut = between_start + price.end
            break
        bounds.append(cut)
    bounds.append(len(line))
    for i, p in enumerate(pns):
        s, e = bounds[i], bounds[i + 1]
        pieces.append(_Segment(line[s:e], _Found(p.start - s, p.end - s, p.value, p.conf)))
    return pieces


def _nearest_brand(index: BrandIndex, text: str, pn: _Found | None):
    matches = index.find(text)
    if not matches:
        return None
    best, best_score = None, None
    for start, end, name in matches:
        if pn is not None and not (end <= pn.start or start >= pn.end):
            continue  # brend raqam ichida
        if pn is None:
            distance = start
        else:
            distance = pn.start - end if end <= pn.start else start - pn.end
        # "for Toyota", "для Тойота", "Toyota uchun" — avtomobil markasi, qism brendi emas
        if _PN_FOR_WORDS.search(text[max(0, start - 8):start]) or _PN_AFTER_WORDS.match(text[end:end + 8]):
            distance += 1000
        if best_score is None or distance < best_score:
            best, best_score = (start, end, name), distance
    if best is None:
        return None
    conf = 0.9 if best_score < 1000 else 0.5
    return _Found(best[0], best[1], best[2], conf)


@dataclass
class _Context:
    """Butun xabarga tegishli ma'lumot (sarlavha va oxirgi qatorlar): "все оригинал", "срок 7-10 дней"."""

    price: _Found | None = None
    currency: str = ""
    lead: _Found | None = None
    kind: _Found | None = None
    country: _Found | None = None
    brand: _Found | None = None
    stock: bool = False


def _context_from(text: str, index: BrandIndex) -> _Context:
    ctx = _Context()
    if not text.strip():
        return ctx
    prices = [p for p in _find_prices(text) if p.conf > 0.5]
    ctx.price = prices[0] if len(prices) == 1 else None
    m = GLOBAL_CURRENCY_RE.search(text)
    if m:
        ctx.currency = currency_code(m.group(1)) or _currency_from_word(m.group(1))
    leads = _find_lead_times(text)
    ctx.lead = leads[0] if leads else None
    ctx.kind = _find_kind(text)
    ctx.country = _find_country(text)
    brands = index.find(text)
    if len({name for _s, _e, name in brands}) == 1:
        s, e, name = brands[0]
        ctx.brand = _Found(s, e, name, 0.7)
    ctx.stock = bool(STOCK_RE.search(text))
    return ctx


def _currency_from_word(word: str) -> str:
    word = word.lower()
    for prefix, code in (("доллар", "USD"), ("dollar", "USD"), ("дирхам", "AED"), ("dirham", "AED"),
                         ("юан", "CNY"), ("yuan", "CNY"), ("рубл", "RUB"), ("евро", "EUR")):
        if word.startswith(prefix):
            return code
    return ""


def _candidate(seg: _Segment, ctx: _Context, index: BrandIndex) -> Candidate:
    text = seg.text
    cand = Candidate(source=_squeeze(text)[:200])
    conf = cand.confidence
    used_spans = []
    if seg.pn is not None:
        cand.part_number = re.sub(r"\s+", " ", str(seg.pn.value)).strip()
        cand.part_number_clean = clean_part_number(cand.part_number)
        conf["part_number"] = seg.pn.conf
        used_spans.append((seg.pn.start, seg.pn.end))

    prices = _find_prices(text)
    part_prices = [p for p in prices if p.conf > 0.5] or prices
    if part_prices:
        first = part_prices[0]
        amount, code = first.value
        cand.price, cand.currency = amount, code
        conf["price"] = first.conf if code else 0.5
        distinct = {p.value for p in part_prices}
        if len(distinct) > 1:
            conf["price"] = round(conf["price"] - 0.25, 2)
            others = ", ".join(f"{format(a.normalize(), 'f')} {c}".strip() for a, c in list(distinct)[:4]
                               if (a, c) != first.value)
            cand.notes.append(f"+ {others}")
    elif ctx.price is not None:
        amount, code = ctx.price.value
        cand.price, cand.currency = amount, code
        conf["price"] = 0.6
    if cand.price is None:
        # Valyutasiz yalang'och son ("48510-60320 Toyota 320", sarlavhada "Цены в AED") — past ishonch bilan
        bare = _bare_number(text, used_spans + [(f.start, f.end) for f in _find_lead_times(text)]
                            + [(q.start, q.end) for q in _find_quantities(text)])
        if bare is not None:
            cand.price, cand.currency = bare.value, ctx.currency
            conf["price"] = 0.6 if ctx.currency else 0.4
            used_spans.append((bare.start, bare.end))
    if cand.price is not None and not cand.currency and ctx.currency:
        cand.currency = ctx.currency
        conf["price"] = max(conf.get("price", 0), 0.7)
    used_spans += [(p.start, p.end) for p in prices]

    quantities = _find_quantities(text)
    if quantities:
        cand.quantity = quantities[0].value
        conf["quantity"] = quantities[0].conf
        used_spans += [(q.start, q.end) for q in quantities]

    leads = _find_lead_times(text)
    lead = leads[0] if leads else None
    if lead is not None:
        conf["lead_time"] = lead.conf
        used_spans += [(f.start, f.end) for f in leads]
    elif ctx.lead is not None:
        lead = ctx.lead
        conf["lead_time"] = round(ctx.lead.conf * 0.85, 2)
    if lead is not None:
        cand.lead_time_min, cand.lead_time_max = lead.value

    brand = _nearest_brand(index, text, seg.pn)
    if brand is not None:
        cand.brand = brand.value
        conf["brand"] = brand.conf
        used_spans.append((brand.start, brand.end))
    elif ctx.brand is not None:
        cand.brand = ctx.brand.value
        conf["brand"] = ctx.brand.conf

    kind = _find_kind(text)
    if kind is not None:
        cand.kind = kind.value
        conf["kind"] = kind.conf
        used_spans.append((kind.start, kind.end))
    elif ctx.kind is not None:
        cand.kind = ctx.kind.value
        conf["kind"] = 0.75
    elif cand.brand in index.original:
        cand.kind, conf["kind"] = "original", 0.6
    elif cand.brand in index.aftermarket:
        cand.kind, conf["kind"] = "analog", 0.6

    country = _find_country(text)
    if country is not None:
        cand.country = country.value
        conf["country"] = country.conf
        used_spans.append((country.start, country.end))
    elif ctx.country is not None:
        cand.country = ctx.country.value
        conf["country"] = 0.6

    stock = STOCK_RE.search(text)
    if stock:
        used_spans.append((stock.start(), stock.end()))
    if stock or ctx.stock:
        cand.notes.append("in stock")

    rest = PLACEHOLDER_RE.sub(" ", _mask(text, used_spans))
    rest = _squeeze(NOTE_STOPWORDS_RE.sub(" ", re.sub(r"(?m)^\s*\d{1,2}[.)]", " ", rest)))
    if len(re.sub(r"\W", "", rest)) >= 3:
        cand.notes.insert(0, rest[:120])
    return cand


_BARE_NUMBER_RE = re.compile(rf"(?<![\w.,]){_NUM}(?![\w.,%])")


def _bare_number(text: str, spans) -> _Found | None:
    masked = re.sub(r"(?m)^\s*\d{1,2}[.)]", lambda m: " " * len(m.group(0)), _mask(text, spans))
    for m in _BARE_NUMBER_RE.finditer(masked):
        amount = parse_number(m.group(0))
        if amount is None:
            continue
        if amount == amount.to_integral() and 1980 <= amount <= 2035:
            continue  # yil
        return _Found(m.start(), m.end(), amount, 0.4)
    return None


def parse_supplier_message(text: str, brand_index: BrandIndex | None = None) -> list[Candidate]:
    """Asosiy funksiya: matndan nomzodlar ro'yxati. Matn oldindan shaxsiy ma'lumotdan tozalangan bo'lishi kerak."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    if not text.strip():
        return []
    index = brand_index or default_brand_index()
    lines = text.split("\n")
    rows = []  # (qator, segmentlar)
    for line in lines:
        masked = _masked(line)
        pns = _part_numbers(masked)
        rows.append((line, _split_line(line, masked, pns) if pns else []))

    pn_rows = [i for i, (_line, segs) in enumerate(rows) if segs]
    if not pn_rows:
        ctx = _Context()
        cand = _candidate(_Segment(text, None), ctx, index)
        return [cand] if cand.price is not None else []

    first, last = pn_rows[0], pn_rows[-1]
    header = "\n".join(line for line, _segs in rows[:first])
    # Oxirgi raqamli qatordan keyingi, narxsiz qatorlar — umumiy izoh ("срок 7-10 дней на все")
    footer_lines = [
        line for line, _segs in rows[last + 1:] if all(p.conf <= 0.5 for p in _find_prices(line))
    ]
    multi = sum(len(segs) for _line, segs in rows) > 1
    ctx = _context_from(header + ("\n" + "\n".join(footer_lines) if multi else ""), index)

    segments: list[_Segment] = []
    for i, (line, segs) in enumerate(rows):
        if i < first:
            continue
        if segs:
            segments.extend(segs)
        elif segments and line.strip():
            # Davom qatori (narx yoki muddat keyingi qatorda) — oxirgi segmentga
            segments[-1].text += "\n" + line

    # Bir qatordagi bir nechta raqam, narx faqat bittasida ("48510-60320 / 48520-60320 по 85$") — hammasiga
    result = []
    for seg in segments[:MAX_CANDIDATES]:
        result.extend(_segment_candidates(seg, ctx, index))
    result = result[:MAX_CANDIDATES]
    if len(result) > 1:
        priced = [c for c in result if c.price is not None]
        if len(priced) == 1:
            for c in result:
                if c.price is None and c.source and priced[0].source and _same_line(c, priced[0], rows):
                    c.price, c.currency = priced[0].price, priced[0].currency
                    c.confidence["price"] = 0.6
    # Bir xil raqam takrorlangan bo'lsa — bittasi qoladi (eng ishonchlisi); bir raqamning turli holatdagi
    # variantlari (original / analog) alohida qoladi
    unique: dict[str, Candidate] = {}
    for cand in result:
        key = (
            f"{cand.brand.lower()}|{cand.part_number_clean}|{cand.kind}" if cand.part_number_clean else id(cand)
        )
        if key not in unique or cand.overall > unique[key].overall:
            unique[key] = cand
    return list(unique.values())


def _alternative_split(seg: _Segment):
    """Bitta raqam, ikki narx va ikkinchi narx tomonida boshqa holat so'zi:
    "LR051630 Land Rover 120$ / 90$ аналог", "48510-60320 оригинал 210$, аналог 95$" → ikki segment
    (birinchi narx — o'z holati bilan, ikkinchisi — ikkinchi holat bilan). Qaytaradi: (seg1, seg2, holat2) yoki None.
    """
    text = seg.text
    line_end = text.find("\n")
    line, tail = (text, "") if line_end < 0 else (text[:line_end], text[line_end:])
    prices = [p for p in _find_prices(line) if p.conf > 0.5 and p.value[1]]
    if len(prices) != 2 or prices[0].value == prices[1].value:
        return None
    first, second = prices
    if seg.pn is not None and seg.pn.end > first.start:
        return None
    sep = re.search(r"[/|;,]", line[first.end:second.start])
    cut = first.end + sep.start() if sep else first.end
    kind2 = _find_kind(line[cut:])
    if kind2 is None:
        return None
    kind1 = _find_kind(line[:cut])
    if kind1 is not None and kind1.value == kind2.value:
        return None
    head = line[:first.start]
    if kind1 is not None and kind1.end <= len(head):
        head = _mask(head, [(kind1.start, kind1.end)])  # birinchi holat so'zi ikkinchi nomzodga o'tmasin
    return (
        _Segment(line[:cut] + tail, seg.pn, seg.head),
        _Segment(head + line[cut:] + tail, seg.pn, seg.head),
        kind2.value,
    )


def _segment_candidates(seg: _Segment, ctx: _Context, index: BrandIndex) -> list[Candidate]:
    split = _alternative_split(seg)
    if split is None:
        return [_candidate(seg, ctx, index)]
    seg1, seg2, kind2 = split
    first, second = _candidate(seg1, ctx, index), _candidate(seg2, ctx, index)
    second.kind = kind2
    second.confidence["kind"] = 0.9
    if (not first.kind or first.kind == kind2) and kind2 in ("analog", "used"):
        # Juftlikda ikkinchisi analog / b/u bo'lsa, birinchisi odatda original
        first.kind = "original"
        first.confidence["kind"] = 0.6
    return [first, second]


def _same_line(a: Candidate, b: Candidate, rows) -> bool:
    for line, segs in rows:
        if len(segs) > 1:
            numbers = {clean_part_number(str(s.pn.value)) for s in segs if s.pn}
            if a.part_number_clean in numbers and b.part_number_clean in numbers:
                return True
    return False


def needs_ai(candidates: list[Candidate]) -> bool:
    """Qoidalar natijasi yetarli emasmi (AI yoqilgan bo'lsa yordam so'rash uchun)."""
    if not candidates:
        return True
    return any(not c.is_complete or c.overall < CONFIDENCE_THRESHOLD for c in candidates)
