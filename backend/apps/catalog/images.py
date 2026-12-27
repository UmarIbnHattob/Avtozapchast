"""Qism rasmlarini bir xil, toza ko'rinishga keltirish (design-system.md §2.4).

Yuklangan har bir rasm:
1. tekshiriladi — Pillow bilan to'liq o'qiladi, faqat JPEG/PNG/WebP, hajmi `UPLOAD_MAX_IMAGE_MB` gacha,
   uzun tomoni kamida `PART_IMAGE_MIN_SIDE` px;
2. EXIF bo'yicha to'g'ri aylantiriladi, barcha metama'lumot (EXIF, GPS, izohlar) olib tashlanadi, sRGB ga o'tkaziladi;
3. "asl nusxa" (master) sifatida saqlanadi — uzun tomoni ko'pi bilan 2400 px, shaffof bo'lsa PNG, aks holda JPEG;
4. bir xil rangli (oq/och) chetlari kesiladi, och fon plitka rangiga (#EAF0FA) almashtiriladi;
5. o'lchamlar (rendition) yasaladi: qism markazda, to'liq ko'rinadi (hech qachon kesilmaydi), atrofida ~6% bo'sh joy:
   thumb 192×192, card 640×480, medium 960×720, large 1600×1200 — WebP (sifat 82) va JPEG (zaxira);
6. har bir o'lchamning pastki o'ng burchagiga sayt logosi qo'yiladi. Unga alohida joy ajratiladi — logo qismni
   hech qachon to'smaydi. Master logosiz saqlanadi: logo o'zgarsa, o'lchamlarni toza rasmdan qayta yasash mumkin.

Fayl nomlarida mazmun xeshi bor (`<id>-<xesh>-v<versiya>-<o'lcham>.webp`) — brauzer keshi rasm o'zgarganda yangilanadi.
"""

from __future__ import annotations

import hashlib
import io
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.utils.translation import gettext as _
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps, UnidentifiedImageError

try:  # LittleCMS — rang profillarini sRGB ga o'tkazish uchun (Pillow g'ildiraklarida bor)
    from PIL import ImageCms
except ImportError:  # pragma: no cover
    ImageCms = None

logger = logging.getLogger(__name__)

# Pipeline o'zgarsa oshiring — `rebuild_part_images` yangi nomli fayllar yasaydi (kesh yangilanadi)
PIPELINE_VERSION = 2

TILE_COLOR = (0xEA, 0xF0, 0xFA)  # --color-tile: ikkala mavzuda ham rasm ostidagi och plitka
RENDITIONS: dict[str, tuple[int, int]] = {
    "thumb": (192, 192),  # telefon ro'yxati (96×96 css, 2x)
    "card": (640, 480),  # katalog to'ri, 4:3
    "medium": (960, 720),  # telefonda qism sahifasi (390–430 px, 2–3x) — 1600 px faylni yuklamaslik uchun
    "large": (1600, 1200),  # qism sahifasi / kattalashtirish, 4:3
}
# O'lcham bo'yicha maksimal kattalashtirish (kichik rasm juda xira bo'lib ketmasin)
MAX_UPSCALE = {"thumb": 4.0, "card": 3.0, "medium": 2.5, "large": 2.0}
PADDING = 0.06
# Sayt logosi (shaffof PNG, `design/logo/autozapchast-logo.svg` dan) va uning rasm eniga nisbatan kengligi
WATERMARK_PATH = Path(__file__).resolve().parent / "assets" / "watermark.png"
WATERMARK_WIDTH = 0.34
WATERMARK_WIDTH_THUMB = 0.62  # kichik kvadratda ham o'qilsin
MASTER_MAX_SIDE = 2400
WEBP_QUALITY = 82
JPEG_QUALITY = 85
MASTER_JPEG_QUALITY = 92
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_PIXELS = 60_000_000  # 60 MP — xotirani himoya qilish

# Chetni kesish va fonni almashtirish chegaralari (0–255, kanal bo'yicha eng katta farq)
TRIM_TOLERANCE = 24  # chet rangidan shu qadar farq qilsa — "obyekt"
BORDER_UNIFORM_SHARE = 0.85  # chet piksellarining kamida shu ulushi bir xil rangda bo'lsa — fon bir xil
BG_TOLERANCE = 16  # fonni almashtirishda (ehtiyotkorroq)
BG_MIN_LUMA = 200  # faqat och (oq, kulrang) fon almashtiriladi
TRIM_MARGIN = 0.015  # kesilgandan keyin obyekt atrofida qoldiriladigan zaxira


def min_side() -> int:
    return int(getattr(settings, "PART_IMAGE_MIN_SIDE", 400))


# --- Tekshirish --------------------------------------------------------------------------------


def _read_bytes(file) -> bytes:
    """FieldFile / UploadedFile / fayl obyektidan baytlarni o'qiydi (pozitsiyani tiklaydi)."""
    obj = getattr(file, "file", None) or file
    if hasattr(obj, "seek"):
        try:
            obj.seek(0)
        except (OSError, ValueError):
            pass
    data = obj.read()
    if hasattr(obj, "seek"):
        try:
            obj.seek(0)
        except (OSError, ValueError):
            pass
    return data


def inspect_image(data: bytes) -> tuple[str, int, int]:
    """Rasmni to'liq o'qib tekshiradi: (format, eni, bo'yi) yoki ValidationError."""
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt = probe.format
            probe.verify()
        if fmt not in ALLOWED_FORMATS:
            raise ValidationError(_("Upload a JPEG, PNG or WebP photo."), code="image_format")
        with Image.open(io.BytesIO(data)) as im:
            width, height = im.size
            if width * height > MAX_PIXELS:
                raise ValidationError(
                    _("The photo resolution is too high (maximum %(mp)s megapixels).")
                    % {"mp": MAX_PIXELS // 1_000_000},
                    code="image_pixels",
                )
            im.load()  # shikastlangan (oxiri kesilgan) fayllar shu yerda ushlanadi
            oriented = ImageOps.exif_transpose(im) if _exif_orientation(im) in (5, 6, 7, 8) else None
            if oriented is not None:
                width, height = oriented.size
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ValidationError(_("The file is not a valid image or is damaged."), code="image_invalid") from exc
    if max(width, height) < min_side():
        raise ValidationError(
            _("The photo is too small (%(width)s×%(height)s px). The long side must be at least %(min)s px.")
            % {"width": width, "height": height, "min": min_side()},
            code="image_small",
        )
    return fmt, width, height


def validate_part_image(file):
    """Model/forma validatori: hajm, format, butunlik va minimal o'lcham."""
    from apps.core.utils import validate_image_size

    if not file:
        return
    validate_image_size(file)
    inspect_image(_read_bytes(file))


def _exif_orientation(im: Image.Image) -> int:
    try:
        return int(im.getexif().get(0x0112, 1) or 1)
    except Exception:  # noqa: BLE001 — buzilgan EXIF: aylantirmaymiz
        return 1


# --- Yuklash va tozalash ----------------------------------------------------------------------------


def load_clean(data: bytes) -> Image.Image:
    """EXIF bo'yicha aylantirilgan, sRGB, metama'lumotsiz RGB yoki RGBA rasm."""
    with Image.open(io.BytesIO(data)) as im:
        im.load()
        icc = im.info.get("icc_profile")
        try:
            im = ImageOps.exif_transpose(im)
        except Exception:  # noqa: BLE001
            logger.warning("EXIF orientatsiyasini o'qib bo'lmadi", exc_info=True)
        has_alpha = im.mode in ("RGBA", "LA", "PA", "RGBa", "La") or (
            im.mode == "P" and "transparency" in im.info
        )
        if icc and ImageCms is not None and im.mode in ("RGB", "RGBA", "CMYK"):
            try:
                src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
                dst = ImageCms.createProfile("sRGB")
                out_mode = "RGBA" if im.mode == "RGBA" else "RGB"
                im = ImageCms.profileToProfile(im, src, dst, outputMode=out_mode)
            except Exception:  # noqa: BLE001 — noto'g'ri profil: oddiy konvertatsiya
                logger.info("ICC profilini qo'llab bo'lmadi", exc_info=True)
        im = im.convert("RGBA" if has_alpha else "RGB")
        if has_alpha and im.getchannel("A").getextrema()[0] == 255:
            im = im.convert("RGB")  # aslida shaffof piksel yo'q
    clean = Image.new(im.mode, im.size)
    clean.paste(im)  # yangi obyekt — `info` (EXIF, ICC, izohlar) bo'sh
    return clean


def _downscale(im: Image.Image, max_side: int) -> Image.Image:
    if max(im.size) <= max_side:
        return im
    scale = max_side / max(im.size)
    size = (max(1, round(im.width * scale)), max(1, round(im.height * scale)))
    return _resize(im, size)


def _resize(im: Image.Image, size: tuple[int, int]) -> Image.Image:
    if im.mode == "RGBA":
        # premultiplied alpha — shaffof chetlarda qora hoshiya chiqmasin
        return im.convert("RGBa").resize(size, Image.Resampling.LANCZOS, reducing_gap=3.0).convert("RGBA")
    return im.resize(size, Image.Resampling.LANCZOS, reducing_gap=3.0)


def encode_master(im: Image.Image) -> tuple[bytes, str]:
    im = _downscale(im, MASTER_MAX_SIDE)
    buf = io.BytesIO()
    if im.mode == "RGBA":
        im.save(buf, "PNG", optimize=True)
        return buf.getvalue(), "png"
    im.save(buf, "JPEG", quality=MASTER_JPEG_QUALITY, optimize=True, progressive=True)
    return buf.getvalue(), "jpg"


# --- Chetlarni kesish va fon --------------------------------------------------------------------------


def _max_channel_diff(rgb: Image.Image, color: tuple[int, int, int]) -> Image.Image:
    diff = ImageChops.difference(rgb, Image.new("RGB", rgb.size, color))
    r, g, b = diff.split()
    return ImageChops.lighter(ImageChops.lighter(r, g), b)


def border_color(rgb: Image.Image) -> tuple[tuple[int, int, int], float]:
    """Chet piksellarining mediana rangi va shu rangga yaqin piksellar ulushi (0..1)."""
    sample = rgb if max(rgb.size) <= 600 else _downscale(rgb, 600)
    w, h = sample.size
    strips = [sample.crop((0, 0, w, 1)), sample.crop((0, h - 1, w, h)),
              sample.crop((0, 0, 1, h)), sample.crop((w - 1, 0, w, h))]
    pixels = [px for strip in strips for px in strip.getdata()]
    channels = list(zip(*pixels))
    median = tuple(sorted(ch)[len(ch) // 2] for ch in channels)
    close = sum(1 for px in pixels if max(abs(px[i] - median[i]) for i in range(3)) <= TRIM_TOLERANCE)
    return median, close / len(pixels)


def _expand_bbox(bbox, size, margin_px):
    left, top, right, bottom = bbox
    return (max(0, left - margin_px), max(0, top - margin_px),
            min(size[0], right + margin_px), min(size[1], bottom + margin_px))


def trim(im: Image.Image) -> tuple[Image.Image, tuple[int, int, int] | None]:
    """Bir xil rangli chetlarni kesadi. Qaytaradi: (rasm, fon rangi yoki None — fon bir xil emas/shaffof)."""
    margin = max(2, round(max(im.size) * TRIM_MARGIN))
    if im.mode == "RGBA":
        mask = im.getchannel("A").point(lambda a: 255 if a > 8 else 0)
        bbox = mask.getbbox()
        return (im.crop(_expand_bbox(bbox, im.size, margin)) if bbox else im), None
    color, share = border_color(im)
    if share < BORDER_UNIFORM_SHARE:
        return im, None  # haqiqiy fotosurat foni — kesmaymiz
    mask = _max_channel_diff(im, color).point(lambda v: 255 if v > TRIM_TOLERANCE else 0)
    mask = mask.filter(ImageFilter.MedianFilter(3))  # JPEG shovqini (alohida nuqtalar) hisobga olinmasin
    bbox = mask.getbbox()
    if not bbox:
        return im, color  # bo'sh rasm — o'zgartirmaymiz
    return im.crop(_expand_bbox(bbox, im.size, margin)), color


def replace_background(im: Image.Image, color: tuple[int, int, int]) -> Image.Image:
    """Chetga TUTASH bo'lgan och fonni shaffof qiladi (obyekt ichidagi oq joylarga tegilmaydi). RGBA qaytaradi."""
    near = _max_channel_diff(im, color).point(lambda v: 255 if v <= BG_TOLERANCE else 0)
    # Tutashlik past o'lchamda hisoblanadi (tez), chegaralar esa to'liq o'lchamdagi niqobdan olinadi
    scale = min(1.0, 320 / max(im.size))
    small_size = (max(1, round(im.width * scale)), max(1, round(im.height * scale)))
    small = near.resize(small_size, Image.Resampling.BOX).point(lambda v: 255 if v >= 128 else 0)
    px = small.load()
    w, h = small.size
    seeds = [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)]
    for seed in seeds:
        if px[seed] == 255:
            ImageDraw.floodfill(small, seed, 128, thresh=0)
    connected = small.point(lambda v: 255 if v == 128 else 0).resize(im.size, Image.Resampling.NEAREST)
    connected = connected.filter(ImageFilter.MaxFilter(5))
    background = ImageChops.multiply(near, connected)
    alpha = ImageOps.invert(background).filter(ImageFilter.GaussianBlur(0.8))
    out = im.convert("RGBA")
    out.putalpha(alpha)
    return out


def prepare(im: Image.Image) -> Image.Image:
    """Rendition uchun tayyorlash: kesish, och fonni almashtirish. RGB yoki RGBA qaytaradi."""
    im = _downscale(im, max(RENDITIONS["large"]))
    im, color = trim(im)
    if color is not None and (0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]) >= BG_MIN_LUMA:
        im = replace_background(im, color)
    return im


@lru_cache(maxsize=8)
def watermark(canvas_width: int) -> Image.Image:
    """Shu kenglikdagi rasm uchun sayt logosi (RGBA)."""
    share = WATERMARK_WIDTH_THUMB if canvas_width <= RENDITIONS["thumb"][0] else WATERMARK_WIDTH
    with Image.open(WATERMARK_PATH) as im:
        logo = im.convert("RGBA")
    width = round(canvas_width * share)
    return _resize(logo, (width, round(logo.height * width / logo.width)))


def render(im: Image.Image, size: tuple[int, int], max_upscale: float | None = None) -> Image.Image:
    """Obyekt markazda, to'liq (contain), har tomonda ~6% bo'sh joy, plitka rangidagi fonda; pastda o'ngda sayt
    logosi (obyekt logo ustidagi maydonga joylanadi). RGB qaytaradi."""
    width, height = size
    pad = round(min(width, height) * PADDING)
    logo = watermark(width)
    box_w, box_h = width - 2 * pad, height - 2 * pad - logo.height - pad // 2
    scale = min(box_w / im.width, box_h / im.height)
    if max_upscale:
        scale = min(scale, max_upscale)
    new_size = (max(1, min(box_w, round(im.width * scale))), max(1, min(box_h, round(im.height * scale))))
    resized = _resize(im, new_size) if new_size != im.size else im
    canvas = Image.new("RGB", size, TILE_COLOR)
    offset = ((width - new_size[0]) // 2, pad + (box_h - new_size[1]) // 2)
    if resized.mode == "RGBA":
        canvas.paste(resized, offset, resized)
    else:
        canvas.paste(resized, offset)
    canvas.paste(logo, (width - pad - logo.width, height - pad - logo.height), logo)
    return canvas


def encode(im: Image.Image, fmt: str) -> bytes:
    buf = io.BytesIO()
    if fmt == "webp":
        im.save(buf, "WEBP", quality=WEBP_QUALITY, method=5)
    else:
        im.save(buf, "JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)
    return buf.getvalue()


# --- Saqlash ------------------------------------------------------------------------------------------


@dataclass
class ProcessResult:
    image_name: str
    width: int
    height: int
    content_hash: str
    renditions: dict
    obsolete: set[str]


def _write(storage, name: str, data: bytes) -> str:
    if storage.exists(name):
        storage.delete(name)
    return storage.save(name, ContentFile(data))


def rendition_files(renditions: dict | None) -> set[str]:
    files = set()
    for entry in (renditions or {}).values():
        if isinstance(entry, dict):
            files.update(v for k, v in entry.items() if k in ("webp", "jpg") and v)
    return files


def process(part_image, *, reencode_master: bool) -> ProcessResult:
    """PartImage uchun master va barcha o'lchamlarni yasaydi. Bazaga yozmaydi (chaqiruvchi yozadi)."""
    storage = part_image.image.storage
    old_name = part_image.image.name
    with storage.open(old_name, "rb") as fh:
        data = fh.read()
    folder = f"parts/{part_image.part_id}"
    source = load_clean(data)
    if reencode_master or not part_image.content_hash:
        master_bytes, ext = encode_master(source)
        content_hash = hashlib.sha256(master_bytes).hexdigest()[:12]
        image_name = _write(storage, f"{folder}/{part_image.pk}-{content_hash}.{ext}", master_bytes)
        source = load_clean(master_bytes)
    else:
        content_hash = part_image.content_hash
        image_name = old_name
    prepared = prepare(source)
    renditions = {}
    for key, size in RENDITIONS.items():
        out = render(prepared, size, MAX_UPSCALE.get(key))
        entry = {"w": size[0], "h": size[1]}
        for fmt in ("webp", "jpg"):
            name = f"{folder}/{part_image.pk}-{content_hash}-v{PIPELINE_VERSION}-{key}.{fmt}"
            entry[fmt] = _write(storage, name, encode(out, fmt))
        renditions[key] = entry
    kept = rendition_files(renditions) | {image_name}
    obsolete = ({old_name} | rendition_files(part_image.renditions)) - kept
    return ProcessResult(image_name, source.width, source.height, content_hash, renditions, obsolete)


def delete_files(storage, names) -> None:
    for name in names:
        if not name:
            continue
        try:
            storage.delete(name)
        except Exception:  # noqa: BLE001 — fayl yo'q yoki ruxsat yo'q: jurnalga yozib, davom etamiz
            logger.warning("Rasm faylini o'chirib bo'lmadi: %s", name, exc_info=True)
