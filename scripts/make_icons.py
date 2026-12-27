#!/usr/bin/env python3
"""Ilova ikonkalarini (PWA, favicon, Android/iOS) BITTA manbadan yaratadi.

Ishlatish (repo ildizidan):

    python scripts/make_icons.py                       # vaqtinchalik "AZ" monogramma
    python scripts/make_icons.py --source logo.png     # haqiqiy logotip (kvadrat PNG, >=4096px, shaffof fon)

    # Joriy logotip (design/logo/ — xarita belgisi + bolt), PNG manba SVG dan render qilinadi:
    python scripts/make_icons.py --source mark-white.png --bg "#14213D" --bg-manager "#FF6B35" \
        --favicon-svg design/logo/autozapchast-app-icon.svg

`--source` berilsa logotip markazga joylashtiriladi (fon rangi --bg / --bg-manager), berilmasa
shriftsiz, geometrik "AZ" monogramma chiziladi (har qanday kompyuterda bir xil natija).

Natija:
  backend/static/img/icons/      — sayt (PWA manifest, favicon, apple-touch-icon)
  mobile/customer/assets/        — @capacitor/assets manbalari (mijoz ilovasi)
  mobile/manager/assets/         — @capacitor/assets manbalari (menejer ilovasi)

Keyin native ikonkalar: `cd mobile && npm run assets` (Android mipmap + iOS AppIcon + splash).
Faqat Pillow kerak (backend/requirements.txt da bor).
"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parent.parent
STATIC_ICONS = REPO / "backend" / "static" / "img" / "icons"
MOBILE = REPO / "mobile"

# Brend ranglari (backend/static/css/tokens.css dagi o'zgaruvchilar bilan bir xil)
CUSTOMER_BG = "#14213D"  # tokens.css --color-header-bg
MANAGER_BG = "#FF6B35"  # tokens.css --color-primary (menejer ilovasi ikonkasi mijoznikidan farqlansin)
FG = "#ffffff"
ACCENT = "#FF6B35"  # tokens.css --color-primary

SS = 4  # antialiasing uchun ichki kattalashtirish


def _hex(c: str) -> tuple[int, int, int, int]:
    c = c.lstrip("#")
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), 255)


def _intersect(p1, p2, p3, p4):
    """Ikki to'g'ri chiziq (p1-p2, p3-p4) kesishish nuqtasi."""
    x1, y1 = p1
    x2, y2 = p2
    x3, y3 = p3
    x4, y4 = p4
    d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    a = x1 * y2 - y1 * x2
    b = x3 * y4 - y3 * x4
    return ((a * (x3 - x4) - (x1 - x2) * b) / d, (a * (y3 - y4) - (y1 - y2) * b) / d)


def monogram_shapes():
    """1000x1000 maydonda "AZ" + aksent chiziq poligonlari (A ichida "teshik" bor)."""
    t = 74  # chiziq qalinligi
    y0, y1 = 300, 640
    # --- A ---
    x0, x1 = 140, 500
    xm = (x0 + x1) / 2
    apex = 64
    ol = ((x0, y1), (xm - apex / 2, y0))
    orr = ((x1, y1), (xm + apex / 2, y0))
    il = ((x0 + t * 1.15, y1), (xm - apex / 2 + t * 1.15, y0))
    ir = ((x1 - t * 1.15, y1), (xm + apex / 2 - t * 1.15, y0))
    inner_apex = _intersect(*il, *ir)
    cb_top, cb_bot = 530, 530 + t * 0.85
    tl = _intersect(*il, (0, cb_top), (1, cb_top))
    tr = _intersect(*ir, (0, cb_top), (1, cb_top))
    bl = _intersect(*il, (0, cb_bot), (1, cb_bot))
    br = _intersect(*ir, (0, cb_bot), (1, cb_bot))
    a_outer = [ol[0], ol[1], orr[1], orr[0], ir[0], br, bl, il[0]]
    a_hole = [inner_apex, tr, tl]
    # --- Z ---
    zx0, zx1 = 545, 860
    k = t * 1.35
    z_poly = [
        (zx0, y0), (zx1, y0), (zx1, y0 + t), (zx0 + k, y1 - t), (zx1, y1 - t),
        (zx1, y1), (zx0, y1), (zx0, y1 - t), (zx1 - k, y0 + t), (zx0, y0 + t),
    ]
    # --- aksent chiziq ---
    bar = [(140, 696), (860, 696), (860, 740), (140, 740)]
    return a_outer, a_hole, z_poly, bar


def _canvas(size: int, bg: str | None, radius: float):
    big = size * SS
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if bg:
        if radius:
            d.rounded_rectangle((0, 0, big - 1, big - 1), radius=int(big * radius), fill=_hex(bg))
        else:
            d.rectangle((0, 0, big, big), fill=_hex(bg))
    return big, img, d


def draw_monogram(size: int, bg: str | None, scale: float, radius: float = 0.0) -> Image.Image:
    """`scale` — monogramma egallaydigan qism (1.0 = butun kenglik)."""
    big, img, d = _canvas(size, bg, radius)
    a_outer, a_hole, z_poly, bar = monogram_shapes()
    # Monogramma 1000 maydonning y=300..748 qismida — vertikal markazlash
    off = big * (1 - scale) / 2
    f = big * scale / 1000
    dy = (500 - (300 + 740) / 2) * f

    def tr(pts):
        return [(off + x * f, off + y * f + dy) for x, y in pts]

    hole = Image.new("L", (big, big), 0)
    ImageDraw.Draw(hole).polygon(tr(a_hole), fill=255)
    letters = Image.new("L", (big, big), 0)
    ld = ImageDraw.Draw(letters)
    ld.polygon(tr(a_outer), fill=255)
    ld.polygon(tr(z_poly), fill=255)
    letters.paste(0, mask=hole)
    img.paste(Image.new("RGBA", (big, big), _hex(FG)), mask=letters)
    d.polygon(tr(bar), fill=_hex(ACCENT))
    return img.resize((size, size), Image.LANCZOS)


def place_logo(src: Image.Image, size: int, bg: str | None, scale: float, radius: float = 0.0) -> Image.Image:
    big, img, _d = _canvas(size, bg, radius)
    inner = int(big * scale)
    logo = src.convert("RGBA").copy()
    # thumbnail() faqat kichraytiradi: kichik manbada katta ikonkalarda belgi mayda chiqib qolardi — resize ikkala tomonga ishlaydi
    k = inner / max(logo.size)
    logo = logo.resize((max(1, round(logo.width * k)), max(1, round(logo.height * k))), Image.LANCZOS)
    img.alpha_composite(logo, ((big - logo.width) // 2, (big - logo.height) // 2))
    return img.resize((size, size), Image.LANCZOS)


def svg_monogram(bg: str) -> str:
    a_outer, a_hole, z_poly, bar = monogram_shapes()
    dy = 500 - (300 + 740) / 2

    def path(*polys):
        return " ".join(
            "M" + " L".join(f"{x:.1f} {y + dy:.1f}" for x, y in p) + " Z" for p in polys
        )

    # 0.9 masshtab, markazda (favicon uchun)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000">'
        f'<rect width="1000" height="1000" rx="180" fill="{bg}"/>'
        '<g transform="translate(50 50) scale(0.9)">'
        f'<path fill="{FG}" fill-rule="evenodd" d="{path(a_outer, a_hole, z_poly)}"/>'
        f'<path fill="{ACCENT}" d="{path(bar)}"/>'
        "</g></svg>\n"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", type=Path, help="Haqiqiy logotip (kvadrat PNG, shaffof fon)")
    ap.add_argument("--bg", default=CUSTOMER_BG, help="Mijoz ilovasi ikonka foni")
    ap.add_argument("--bg-manager", default=MANAGER_BG, help="Menejer ilovasi ikonka foni")
    ap.add_argument("--favicon-svg", type=Path, help="Vektor favicon (tayyor SVG; berilsa favicon.svg shundan olinadi)")
    args = ap.parse_args()
    src = Image.open(args.source) if args.source else None

    def render(size, bg, scale, radius=0.0):
        if src is not None:
            return place_logo(src, size, bg, scale, radius)
        return draw_monogram(size, bg, scale, radius)

    STATIC_ICONS.mkdir(parents=True, exist_ok=True)
    for prefix, bg in (("", args.bg), ("manager-", args.bg_manager)):
        # "any" ikonkalar: yumaloq burchakli kvadrat
        for s in (48, 72, 96, 128, 144, 152, 192, 256, 384, 512, 1024):
            render(s, bg, 0.82, 0.18).save(STATIC_ICONS / f"{prefix}icon-{s}.png", optimize=True)
        # maskable: to'liq fon, belgi markaziy 80% xavfsiz doira ichida
        for s in (192, 512):
            render(s, bg, 0.62).save(STATIC_ICONS / f"{prefix}maskable-{s}.png", optimize=True)
        # iOS: shaffoflik yo'q, burchaklarni tizim yumaloqlaydi
        render(180, bg, 0.78).convert("RGB").save(STATIC_ICONS / f"{prefix}apple-touch-icon.png", optimize=True)

    # favicon.ico (16/32/48) va favicon.svg
    render(256, args.bg, 0.9, 0.18).save(STATIC_ICONS / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    render(32, args.bg, 0.9, 0.18).save(STATIC_ICONS / "favicon-32.png", optimize=True)
    if args.favicon_svg:
        (STATIC_ICONS / "favicon.svg").write_text(args.favicon_svg.read_text(encoding="utf-8"), encoding="utf-8")
    elif src is None:
        (STATIC_ICONS / "favicon.svg").write_text(svg_monogram(args.bg), encoding="utf-8")
    else:
        # Haqiqiy logotipdan SVG yasab bo'lmaydi — SVG ichiga PNG joylanadi
        render(512, args.bg, 0.9, 0.18).save(STATIC_ICONS / "favicon-512.png", optimize=True)
        (STATIC_ICONS / "favicon.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
            '<image width="512" height="512" href="favicon-512.png"/></svg>\n',
            encoding="utf-8",
        )

    # Capacitor (@capacitor/assets) manbalari
    for flavor, bg in (("customer", args.bg), ("manager", args.bg_manager)):
        out = MOBILE / flavor / "assets"
        out.mkdir(parents=True, exist_ok=True)
        render(1024, bg, 0.7).convert("RGB").save(out / "icon-only.png", optimize=True)
        # Android adaptive ikonka: @capacitor/assets oldingi qatlamni 16.7% ichkariga suradi (xavfsiz zona),
        # shuning uchun belgi rasmning ~80% ini egallaydi
        render(1024, None, 0.8).save(out / "icon-foreground.png", optimize=True)
        Image.new("RGB", (1024, 1024), _hex(bg)[:3]).save(out / "icon-background.png", optimize=True)
        splash = Image.new("RGB", (2732, 2732), _hex(bg)[:3])
        logo = render(700, None, 1.0)
        splash.paste(logo, ((2732 - 700) // 2, (2732 - 700) // 2), logo)
        splash.save(out / "splash.png", optimize=True)
        splash.save(out / "splash-dark.png", optimize=True)

    print(f"Tayyor: {STATIC_ICONS.relative_to(REPO)} va mobile/*/assets")


if __name__ == "__main__":
    main()
