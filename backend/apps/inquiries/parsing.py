"""Erkin matndan avtomobil va qismlarni ajratish (saytdagi so'rov shakli, bot, menejerning tez qo'shishi)."""

import re

from apps.core.utils import is_standard_vin, is_valid_vin, normalize_vin
from apps.vehicles.models import Make

# --- Qismlar ----------------------------------------------------------------------------

# Soni faqat aniq yozilgan bo'lsa olinadi (qator yoki "|" dan oldingi qism oxirida):
#   "Moy filtri × 2", "Moy filtri *2", "Moy filtri, x2", "Moy filtri - x2", "Amortizator 2 ta", "Svecha 4 dona".
# Lotin "x" faqat oldida vergul/chiziqcha bo'lsa — "Kolodka bmw x5", "Bolt M8 x 20" — model/o'lcham, son emas.
_QTY_PATTERNS = (
    re.compile(r"^(?P<name>.+?)\s*[×*]\s*(?P<q>\d{1,3})$"),
    re.compile(r"^(?P<name>.+?)\s*[,;\-–—]\s*[xXхХ]\s*(?P<q>\d{1,3})$"),
    re.compile(r"^(?P<name>.+?)[\s,;\-–—]+(?P<q>\d{1,3})\s*(?i:ta|dona|та|дона|шт|pcs|pc)\.?$"),
)
# "|" dan keyingi qism raqam — unda bo'shliq + "x3" model nomi bo'lishi mumkin emas, son deb olinadi
_QTY_AFTER_NUMBER = re.compile(r"^(?P<name>.+?)\s+[xXхХ]\s*(?P<q>\d{1,3})$")
_NAME_TRAILING = " ,;-–—"
# "Amortizator KYB (48510-60320) 2 dona" — qavs ichidagi qism raqami (katalogdan shunday to'ldiriladi)
_NUMBER_IN_BRACKETS = re.compile(r"^(?P<name>[^()|]+?)\s*\((?P<num>[A-Za-z0-9][A-Za-z0-9 .\-/]{4,62})\)\s*(?P<rest>[^()|]*)$")
_YEARS_RANGE = re.compile(r"^(19|20)\d{2}\s*[-–/]\s*((19|20)\d{2})?$")


def _split_quantity(text: str, part_number: bool = False) -> tuple[str, int | None]:
    text = text.strip()
    patterns = _QTY_PATTERNS + ((_QTY_AFTER_NUMBER,) if part_number else ())
    for pattern in patterns:
        match = pattern.match(text)
        if match:
            name = match.group("name").strip().rstrip(_NAME_TRAILING).strip()
            if name:
                return name, int(match.group("q"))
    return text, None


def _bracket_number(line: str) -> str:
    """"nomi (raqami) 2 dona" → "nomi 2 dona | raqami". Yillar oralig'i va so'zlar raqam hisoblanmaydi."""
    match = _NUMBER_IN_BRACKETS.match(line)
    if not match:
        return line
    number = match.group("num").strip()
    if sum(c.isdigit() for c in number) < 4 or _YEARS_RANGE.match(number):
        return line
    return f"{match.group('name')} {match.group('rest')}".strip() + f" | {number}"


def parse_parts(text: str) -> list[dict]:
    """Har bir qator — bitta qism. Oxirida "× 2" (yoki *2, "2 ta", "2 dona") bo'lsa — soni.
    "nomi | raqami" yoki "nomi (raqami)" ko'rinishida yozilsa, raqam alohida olinadi (son "|" dan oldin ham,
    keyin ham yozilishi mumkin)."""
    items = []
    for raw in (text or "").splitlines():
        line = _bracket_number(raw.strip().lstrip("-•*").strip())
        if not line:
            continue
        part_number = ""
        if "|" in line:
            line, part_number = (x.strip() for x in line.split("|", 1))
        line, quantity = _split_quantity(line)
        if quantity is None and part_number:
            part_number, quantity = _split_quantity(part_number, part_number=True)
        if not line:
            continue
        quantity = quantity or 1
        items.append({"name": line[:255], "part_number": part_number[:64], "quantity": max(1, min(quantity, 999))})
    return items


# --- Avtomobil ----------------------------------------------------------------------------

_YEAR_RE = re.compile(r"\b(19[5-9]\d|20[0-4]\d)\b")
_FRAME_RE = re.compile(r"^[A-Z0-9]{3,8}-\d{4,8}$")  # Yaponiya ichki bozori: GRS200-1234567


def match_vehicle(text: str) -> dict:
    """"Toyota Land Cruiser 200 2015" → marka, model (ro'yxatda bo'lsa) va yil."""
    text = (text or "").strip()
    result = {"vehicle_text": text[:200], "make_id": None, "model_id": None, "year": None}
    year = _YEAR_RE.search(text)
    if year:
        result["year"] = int(year.group(1))
    low = " " + " ".join(re.sub(r"[,;()]", " ", text.lower()).split()) + " "
    makes = sorted(Make.objects.filter(is_active=True).values_list("id", "name"), key=lambda m: -len(m[1]))
    for make_id, name in makes:
        if f" {name.lower()} " in low:
            result["make_id"] = make_id
            make = Make.objects.get(pk=make_id)
            models_ = sorted(make.models.filter(is_active=True).values_list("id", "name"), key=lambda m: -len(m[1]))
            for model_id, model_name in models_:
                if f" {model_name.lower()} " in low:
                    result["model_id"] = model_id
                    break
            break
    return result


def _looks_like_vin(token: str) -> bool:
    """Bitta so'z VIN yoki kuzov raqamiga o'xshaydimi. Bitta-ikkita belgisi xato yozilgan VIN ham o'tadi —
    menejer uni ko'rib aniqlashtiradi; "Camry2018" kabi so'z o'tmaydi."""
    if _FRAME_RE.match(token):
        return True
    if not is_valid_vin(token) or "-" in token or not 11 <= len(token) <= 20:
        return False
    return sum(c.isdigit() for c in token) >= 4


def parse_vehicle(text: str) -> dict:
    """Bitta maydonga yozilgan avtomobil: VIN, marka-model-yil yoki ikkalasi birga.
    Natija: vin, vehicle_text (VIN'siz qolgan matn), make_id, model_id, year."""
    text = " ".join((text or "").split())
    vin = ""
    rest = []
    for token in text.split(" "):
        candidate = token.strip(".,;:()").upper()
        if not vin and _looks_like_vin(candidate):
            vin = candidate
        else:
            rest.append(token)
    remainder = " ".join(rest)
    if vin and remainder.strip(" .,;:()").upper() in {"VIN", "VIN CODE", "ВИН"}:
        remainder = ""
    result = match_vehicle(remainder)
    if not vin and not result["make_id"]:
        # Bo'shliqlar bilan yozilgan VIN: "JTMHV05J6 04123456"
        joined = normalize_vin(re.sub(r"^\s*(vin|вин)\b[\s:.-]*", "", text, flags=re.IGNORECASE))
        if is_standard_vin(joined) and sum(c.isdigit() for c in joined) >= 4 and joined[-3:].isdigit():
            return {"vin": joined, "vehicle_text": "", "make_id": None, "model_id": None, "year": None}
    return {"vin": vin, **result}
