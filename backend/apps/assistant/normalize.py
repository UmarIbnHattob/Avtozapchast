"""Mijoz yozgan qism nomini normallashtirish (qoidalar, AI'siz): kirill↔lotin, sinonimlar lug'ati (uz/ru/en).

Misol: "old amortizatr", "амортизатор передний", "shock absorber" → bitta tushuncha "amortizator" va qidiruv uchun
barcha yozilishlar (Amortizator / Амортизатор / Shock absorber ...). Menejer panelida katalogdan taklif berish uchun
ishlatiladi; ommaviy qidiruv ham keyinchalik `expand_search_terms` / `catalog_suggestions` dan foydalanishi mumkin.
"""

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from django.db.models import Q

from apps.core.utils import clean_part_number, latin_to_cyrillic

# kalit → nomlar (uz lotin, ru, en) va muqobil yozilishlar (lotin harflarida; kirill matn avval lotinga o'giriladi)
PART_SYNONYMS = {
    "amortizator": {
        "uz": "Amortizator", "ru": "Амортизатор", "en": "Shock absorber",
        "variants": ["amortizator", "amortizatr", "amortisator", "amartizator", "shock absorber", "shock", "strut",
                     "stoyka", "stoika"],
    },
    "brake_pads": {
        "uz": "Tormoz kolodkasi", "ru": "Тормозные колодки", "en": "Brake pads",
        "variants": ["kolodka", "kolodki", "kolodkasi", "brake pad", "brake pads", "tormoz kolodka", "pads",
                     "tormoznie kolodki"],
    },
    "brake_disc": {
        "uz": "Tormoz diski", "ru": "Тормозной диск", "en": "Brake disc",
        "variants": ["tormoz diski", "tormoz disk", "brake disc", "brake disk", "rotor", "tormoznoy disk"],
    },
    "radiator": {
        "uz": "Radiator", "ru": "Радиатор", "en": "Radiator",
        "variants": ["radiator", "radiyator", "radiatr"],
    },
    "generator": {
        "uz": "Generator", "ru": "Генератор", "en": "Alternator",
        "variants": ["generator", "genarator", "alternator", "dinamo"],
    },
    "starter": {
        "uz": "Starter", "ru": "Стартер", "en": "Starter",
        "variants": ["starter", "startr", "startyor", "starter motor"],
    },
    "oil_filter": {
        "uz": "Moy filtri", "ru": "Масляный фильтр", "en": "Oil filter",
        "variants": ["moy filtri", "moy filtr", "maslyaniy filtr", "maslyanyy filtr", "oil filter"],
    },
    "air_filter": {
        "uz": "Havo filtri", "ru": "Воздушный фильтр", "en": "Air filter",
        "variants": ["havo filtri", "havo filtr", "vozdushniy filtr", "vozdushnyy filtr", "air filter"],
    },
    "cabin_filter": {
        "uz": "Salon filtri", "ru": "Салонный фильтр", "en": "Cabin filter",
        "variants": ["salon filtri", "salon filtr", "salonniy filtr", "salonnyy filtr", "cabin filter",
                     "pollen filter"],
    },
    "fuel_filter": {
        "uz": "Yoqilg'i filtri", "ru": "Топливный фильтр", "en": "Fuel filter",
        "variants": ["yoqilgi filtri", "benzin filtri", "toplivniy filtr", "toplivnyy filtr", "fuel filter"],
    },
    "filter": {
        "uz": "Filtr", "ru": "Фильтр", "en": "Filter",
        "variants": ["filtr", "filtri", "filter"],
    },
    "spark_plug": {
        "uz": "Sham", "ru": "Свеча зажигания", "en": "Spark plug",
        "variants": ["sham", "shamlar", "svecha", "svechi", "spark plug", "spark plugs"],
    },
    "ignition_coil": {
        "uz": "O't oldirish g'altagi", "ru": "Катушка зажигания", "en": "Ignition coil",
        "variants": ["katushka", "ignition coil", "coil"],
    },
    "headlight": {
        "uz": "Fara", "ru": "Фара", "en": "Headlight",
        "variants": ["fara", "fary", "fari", "faralar", "headlight", "headlamp"],
    },
    "tail_light": {
        "uz": "Orqa chiroq", "ru": "Задний фонарь", "en": "Tail light",
        "variants": ["stop chiroq", "orqa chiroq", "fonar", "zadniy fonar", "tail light", "taillight"],
    },
    "bumper": {
        "uz": "Bamper", "ru": "Бампер", "en": "Bumper",
        "variants": ["bamper", "bumper"],
    },
    "mirror": {
        "uz": "Ko'zgu", "ru": "Зеркало", "en": "Mirror",
        "variants": ["kozgu", "oyna kozgu", "zerkalo", "mirror"],
    },
    "windshield": {
        "uz": "Old oyna", "ru": "Лобовое стекло", "en": "Windshield",
        "variants": ["old oyna", "lobovoe steklo", "lobovoy", "windshield", "windscreen"],
    },
    "tie_rod": {
        "uz": "Rul tyagasi", "ru": "Рулевая тяга", "en": "Tie rod",
        "variants": ["rul tyagasi", "rulevaya tyaga", "tyaga", "tie rod", "rulevoy nakonechnik", "nakonechnik",
                     "tie rod end"],
    },
    "cv_joint": {
        "uz": "Shrus", "ru": "ШРУС", "en": "CV joint",
        "variants": ["shrus", "granata", "cv joint", "cv axle"],
    },
    "bearing": {
        "uz": "Podshipnik", "ru": "Подшипник", "en": "Bearing",
        "variants": ["podshipnik", "podshibnik", "bearing", "wheel bearing"],
    },
    "hub": {
        "uz": "Stupitsa", "ru": "Ступица", "en": "Wheel hub",
        "variants": ["stupitsa", "stupica", "wheel hub", "hub"],
    },
    "control_arm": {
        "uz": "Richag", "ru": "Рычаг", "en": "Control arm",
        "variants": ["richag", "rychag", "control arm", "wishbone"],
    },
    "ball_joint": {
        "uz": "Sharovoy", "ru": "Шаровая опора", "en": "Ball joint",
        "variants": ["sharovoy", "sharovaya", "sharovaya opora", "ball joint"],
    },
    "silent_block": {
        "uz": "Saylentblok", "ru": "Сайлентблок", "en": "Bushing",
        "variants": ["saylentblok", "sayletblok", "saylent blok", "silent block", "silentblock", "bushing"],
    },
    "stabilizer_link": {
        "uz": "Stabilizator tyagasi", "ru": "Стойка стабилизатора", "en": "Stabilizer link",
        "variants": ["stabilizator", "stoyka stabilizatora", "stabilizer link", "sway bar link"],
    },
    "water_pump": {
        "uz": "Pompa", "ru": "Помпа", "en": "Water pump",
        "variants": ["pompa", "vodyanoy nasos", "suv nasosi", "water pump"],
    },
    "thermostat": {
        "uz": "Termostat", "ru": "Термостат", "en": "Thermostat",
        "variants": ["termostat", "thermostat"],
    },
    "ac_compressor": {
        "uz": "Konditsioner kompressori", "ru": "Компрессор кондиционера", "en": "AC compressor",
        "variants": ["kompressor", "konditsioner kompressori", "kompressor konditsionera", "ac compressor"],
    },
    "belt": {
        "uz": "Remen", "ru": "Ремень", "en": "Belt",
        "variants": ["remen", "remeni", "belt", "drive belt"],
    },
    "timing_belt": {
        "uz": "GRM remeni", "ru": "Ремень ГРМ", "en": "Timing belt",
        "variants": ["grm", "remen grm", "grm remeni", "timing belt"],
    },
    "timing_chain": {
        "uz": "GRM zanjiri", "ru": "Цепь ГРМ", "en": "Timing chain",
        "variants": ["zanjir", "tsep", "tsep grm", "timing chain"],
    },
    "clutch": {
        "uz": "Stseplenie", "ru": "Сцепление", "en": "Clutch kit",
        "variants": ["stseplenie", "sceplenie", "ilashish", "clutch", "clutch kit", "disk stsepleniya"],
    },
    "sensor": {
        "uz": "Datchik", "ru": "Датчик", "en": "Sensor",
        "variants": ["datchik", "sensor"],
    },
    "injector": {
        "uz": "Forsunka", "ru": "Форсунка", "en": "Injector",
        "variants": ["forsunka", "injektor", "inzhektor", "injector"],
    },
    "gasket": {
        "uz": "Prokladka", "ru": "Прокладка", "en": "Gasket",
        "variants": ["prokladka", "gasket"],
    },
    "oil_seal": {
        "uz": "Salnik", "ru": "Сальник", "en": "Oil seal",
        "variants": ["salnik", "oil seal"],
    },
    "fuel_pump": {
        "uz": "Benzonasos", "ru": "Топливный насос", "en": "Fuel pump",
        "variants": ["benzonasos", "toplivniy nasos", "toplivnyy nasos", "fuel pump"],
    },
    "battery": {
        "uz": "Akkumulyator", "ru": "Аккумулятор", "en": "Battery",
        "variants": ["akkumulyator", "akumulyator", "akkumlyator", "battery"],
    },
}

# O'zbekistonda keng tarqalgan avtomobillar (qidiruv uchun ishora)
VEHICLE_SYNONYMS = {
    "Toyota Land Cruiser": [
        "land cruiser", "lend kruzer", "lend kruiser", "lend krizer", "land kruzer", "крузер", "ленд крузер",
    ],
    "Toyota Camry": ["camry", "kamri"],
    "Chevrolet Cobalt": ["cobalt", "kobalt"],
    "Chevrolet Gentra": ["gentra", "jentra", "dzhentra"],
    "Chevrolet Lacetti": ["lacetti", "lasetti", "laseti", "ласетти"],
    "Chevrolet Nexia": ["nexia", "neksiya", "neksia", "nexiya"],
    "Chevrolet Malibu": ["malibu"],
    "Chevrolet Spark": ["spark"],
    "Chevrolet Damas": ["damas"],
    "Chevrolet Tracker": ["tracker", "treker"],
    "Hyundai Sonata": ["sonata"],
    "Kia K5": ["k5"],
    "BYD Song": ["byd song"],
    "Lexus LX": ["lx570", "lx 570", "lx600", "lx 600"],
}

# Kirill → lotin (o'zbek lotin yozuviga yaqin; rus so'zlari ham tushunarli chiqadi: "фильтр" → "filtr")
_CYR_TO_LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i",
    "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t",
    "у": "u", "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "",
    "э": "e", "ю": "yu", "я": "ya", "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h",
}
_CYRILLIC = re.compile(r"[а-яёўқғҳ]", re.IGNORECASE)
_TOKEN = re.compile(r"[a-zа-яёўқғҳ0-9'’ʻ‘-]+", re.IGNORECASE)
_PART_NUMBER_TOKEN = re.compile(r"(?<![\w-])[A-Z0-9](?:[A-Z0-9]|[-.](?=[A-Z0-9])){4,30}(?![\w])", re.IGNORECASE)


def cyrillic_to_latin(text: str) -> str:
    result = []
    for ch in text:
        low = ch.lower()
        out = _CYR_TO_LAT.get(low)
        if out is None:
            result.append(ch)
        else:
            result.append(out.capitalize() if ch.isupper() and out else out)
    return "".join(result)


def _fold(text: str) -> str:
    """Taqqoslash uchun: kichik harf, lotin, tutuq belgilarisiz, ortiqcha bo'shliqsiz."""
    text = cyrillic_to_latin(text.lower()) if _CYRILLIC.search(text) else text.lower()
    text = re.sub(r"['’ʻ‘`]", "", text)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


fold_text = _fold  # ommaviy nom (katalog kategoriyalari qidiruvi ham ishlatadi)


def _token_matches(token: str, variant: str) -> bool:
    if token == variant:
        return True
    if len(variant) >= 5:
        stem = variant[: max(5, len(variant) - 2)]
        if token.startswith(stem):
            return True
        if len(token) >= 5 and SequenceMatcher(None, token, variant).ratio() >= 0.84:
            return True
    return False


def _phrase_matches(folded: str, tokens: list[str], variant: str) -> bool:
    if " " in variant:
        if f" {variant} " in f" {folded} ":
            return True
        # Ko'p so'zli: har bir so'z mos kelishi kerak (masalan, "kolodki tormoznie")
        parts = variant.split()
        return all(any(_token_matches(t, p) for t in tokens) for p in parts)
    return any(_token_matches(t, variant) for t in tokens)


@dataclass
class NormalizedQuery:
    original: str
    concepts: list[dict] = field(default_factory=list)  # [{"key", "uz", "ru", "en"}]
    vehicles: list[str] = field(default_factory=list)
    part_numbers: list[str] = field(default_factory=list)  # tozalangan
    search_terms: list[str] = field(default_factory=list)  # barcha tillardagi nomlar + asl so'zlar

    @property
    def is_empty(self) -> bool:
        return not (self.concepts or self.part_numbers)


def normalize_part_description(text: str) -> NormalizedQuery:
    """Qoidalar asosida: tushunchalar (sinonimlar), avtomobil ishorasi, qism raqamlari va qidiruv so'zlari."""
    text = (text or "").strip()[:500]
    result = NormalizedQuery(original=text)
    if not text:
        return result
    folded = _fold(text)
    tokens = folded.split()

    matched = []
    for key, entry in PART_SYNONYMS.items():
        if any(_phrase_matches(folded, tokens, _fold(v)) for v in entry["variants"]):
            matched.append(key)
    # Umumiy "filtr" aniqroq filtr topilsa — tushirib qoldiriladi
    if "filter" in matched and any(k.endswith("_filter") for k in matched):
        matched.remove("filter")
    if "amortizator" in matched and "stabilizer_link" in matched and not re.search(r"amorti|shock", folded):
        matched.remove("amortizator")
    if "belt" in matched and "timing_belt" in matched:
        matched.remove("belt")
    for key in matched:
        entry = PART_SYNONYMS[key]
        result.concepts.append({"key": key, "uz": entry["uz"], "ru": entry["ru"], "en": entry["en"]})

    for name, variants in VEHICLE_SYNONYMS.items():
        if any(_phrase_matches(folded, tokens, _fold(v)) for v in variants):
            result.vehicles.append(name)

    for m in _PART_NUMBER_TOKEN.finditer(text):
        clean = clean_part_number(m.group(0))
        if len(clean) >= 5 and sum(ch.isdigit() for ch in clean) >= 3 and clean not in result.part_numbers:
            result.part_numbers.append(clean)

    terms: list[str] = []
    for concept in result.concepts:
        for value in (concept["uz"], latin_to_cyrillic(concept["uz"]), concept["ru"], concept["en"]):
            if value not in terms:
                terms.append(value)
    result.search_terms = terms
    return result


def expand_search_terms(query: str) -> list[str]:
    """Ommaviy qidiruv uchun: so'rov + uning barcha tillardagi sinonimlari (takrorsiz)."""
    query = (query or "").strip()
    terms = [query] if query else []
    for term in normalize_part_description(query).search_terms:
        if term.lower() not in {t.lower() for t in terms}:
            terms.append(term)
    return terms


def catalog_suggestions(text: str, limit: int = 8, qs=None, normalized: NormalizedQuery | None = None):
    """Katalogdagi mos qismlar: qism raqami (tozalangan) yoki nom (4 tildagi maydonlar) bo'yicha.

    Qaytaradi: (NormalizedQuery, [Part]). Ommaviy qidiruv ham shu funksiyani ishlatishi mumkin (`qs` bilan
    faqat ko'rinadigan qismlarni berib). `normalized` — oldindan tayyorlangan natija (masalan, AI bilan)."""
    from apps.catalog.models import Part

    normalized = normalized or normalize_part_description(text)
    qs = qs if qs is not None else Part.objects.all()
    cond = Q()
    for number in normalized.part_numbers:
        cond |= Q(number_clean=number) | Q(number_clean__startswith=number)
    name_fields = ["name", "name_uz", "name_uz_cyrl", "name_ru", "name_en"]
    model_fields = {f.name for f in Part._meta.get_fields()}
    name_fields = [f for f in name_fields if f in model_fields]
    for term in normalized.search_terms:
        if len(term) >= 3:
            for name in name_fields:
                cond |= Q(**{f"{name}__icontains": term})
    # Kategoriya nomlari va kalit so'zlari (4 tilda): "balon" → Shinalar, "kolodka" → Tormoz kolodkalari
    from apps.catalog.services import matched_category_ids

    category_ids = matched_category_ids(normalized.original or text)
    if category_ids:
        cond |= Q(category_id__in=category_ids)
    if not cond:
        return normalized, []
    parts = list(qs.filter(cond).select_related("brand").distinct().order_by("brand__name", "number_clean")[:limit])
    # Raqam bo'yicha aniq mos keluvchilar oldin
    parts.sort(key=lambda p: (p.number_clean not in normalized.part_numbers,))
    return normalized, parts
