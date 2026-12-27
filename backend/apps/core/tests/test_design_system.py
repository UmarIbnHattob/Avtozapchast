"""Dizayn tizimi asosi (design/design-system.md): ikonka tegi, holat belgilari, mavzu skripti, bazaviy shablonlar."""

import re

import pytest
from django.conf import settings
from django.contrib.messages import constants as message_levels
from django.template import Context, Template
from django.urls import reverse
from django.utils import translation

from apps.core.templatetags.ui import BADGE_TREATMENTS, THEME_STORAGE_KEY, icon_names, status_badge
from apps.inquiries.models import Inquiry
from apps.orders.models import Order, PaymentClaim, ReturnRequest

LANGS = [code for code, _name in settings.LANGUAGES]
STATIC = settings.BASE_DIR / "static"
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\uFF0B]")


def render(source, **context):
    return Template("{% load ui %}" + source).render(Context(context))


def _url(name, lang, *args):
    with translation.override(lang):
        return reverse(name, args=args)


# --- {% icon %} ---------------------------------------------------------------------------


def test_sprite_has_spec_icons():
    """§2.4 dagi barcha ikonkalar spraytda (house = Lucide'dagi "home")."""
    spec = (
        "arrow-left arrow-right chevron-right chevron-down plus check x search car truck package map-pin layout-grid "
        "layout-dashboard house user users camera calendar clock shield rotate-ccw send bell clipboard-list menu "
        "arrow-left-right trash-2 phone pencil wifi-off settings log-out plane sun moon"
    ).split()
    assert set(spec) <= icon_names()
    assert "sparkles" not in icon_names()


def test_icon_is_decorative_by_default():
    html = render('{% icon "search" %}')
    assert 'aria-hidden="true"' in html and 'focusable="false"' in html
    assert 'class="icon"' in html and 'width="20" height="20"' in html
    assert re.search(r'<use href="/static/img/icons\.svg#search"></use>', html)
    assert "role=" not in html


def test_icon_with_label_size_and_class():
    html = render('{% icon "bell" size=24 label=title class="extra" %}', title='Bildirish "nomalar"')
    assert 'role="img"' in html and 'aria-label="Bildirish &quot;nomalar&quot;"' in html
    assert "aria-hidden" not in html
    assert 'class="icon icon-24 extra"' in html and 'width="24"' in html


def test_unknown_icon_falls_back_to_package(caplog):
    with caplog.at_level("WARNING"):
        html = render('{% icon "rocket-emoji" %}')
    assert "#package" in html and "rocket-emoji" in caplog.text


def test_category_icons_exist_in_sprite():
    from apps.catalog.models import CategoryIcon

    assert set(CategoryIcon.values) <= icon_names(), set(CategoryIcon.values) - icon_names()


def test_templates_use_known_icons_only():
    names = set()
    for path in (settings.BASE_DIR / "templates").rglob("*.html"):
        names |= set(re.findall(r'\{% icon "([a-z0-9-]+)"', path.read_text(encoding="utf-8")))
    assert names and names <= icon_names(), names - icon_names()


# --- status_badge -------------------------------------------------------------------------


def test_every_status_has_a_treatment():
    assert set(BADGE_TREATMENTS["inquiry"]) == set(Inquiry.Status.values)
    assert set(BADGE_TREATMENTS["order"]) == set(Order.Status.values)
    assert set(BADGE_TREATMENTS["returnrequest"]) == set(ReturnRequest.Status.values)
    assert set(BADGE_TREATMENTS["paymentclaim"]) == set(PaymentClaim.Status.values)


@pytest.mark.parametrize(
    "code, kind, expected",
    [
        ("new", "", "badge badge-info"),
        ("in_review", "inquiry", "badge badge-neutral"),
        ("needs_info", "", "badge badge-soft-warning"),
        ("quoted", "", "badge badge-soft-info"),
        ("accepted", "", "badge badge-soft-success"),
        ("not_found", "", "badge badge-outline-neutral"),
        ("rejected", "inquiry", "badge badge-soft-danger"),
        ("awaiting_advance", "", "badge badge-soft-warning"),
        ("advance_received", "", "badge badge-soft-success"),
        ("ordered_abroad", "order", "badge badge-neutral"),
        ("in_transit", "", "badge badge-soft-info"),
        ("at_customs", "", "badge badge-soft-warning"),
        ("arrived", "", "badge badge-soft-success"),
        ("shipped", "", "badge badge-info"),
        ("ready_for_pickup", "", "badge badge-info"),
        ("completed", "", "badge badge-outline-success"),
        ("cancelled", "order", "badge badge-soft-danger"),
        ("returned", "", "badge badge-outline-neutral"),
        ("refunded", "return", "badge badge-outline-success"),
        ("pending", "claim", "badge badge-soft-info"),
        ("used", "quote", "badge badge-used"),
        ("telegram", "channel", "badge badge-neutral"),
        ("mystery", "", "badge badge-neutral"),
        ("", "", "badge badge-neutral"),
    ],
)
def test_status_badge_codes(code, kind, expected):
    assert status_badge(code, kind) == expected


def test_status_badge_from_model_instance():
    assert status_badge(Order(status=Order.Status.AT_CUSTOMS)) == "badge badge-soft-warning"
    assert status_badge(Inquiry(status=Inquiry.Status.NEW)) == "badge badge-info"
    # "rejected" — so'rovda va qaytarishda bir xil kod, model nomidan ajratiladi
    assert status_badge(ReturnRequest(status=ReturnRequest.Status.REJECTED)) == "badge badge-soft-danger"
    assert status_badge(PaymentClaim(status=PaymentClaim.Status.CONFIRMED)) == "badge badge-soft-success"
    assert render("{{ o|status_badge }}", o=Order(status="completed")) == "badge badge-outline-success"


def test_badge_classes_exist_in_css():
    css = (STATIC / "css" / "components.css").read_text(encoding="utf-8")
    treatments = {t for group in BADGE_TREATMENTS.values() for t in group.values()} | {"neutral"}
    for t in treatments:
        assert f".badge-{t} " in css or f".badge-{t}," in css, t


# --- Mavzu: bo'yashdan oldingi skript, tokenlar, manifest ranglari ---------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("lang", LANGS)
def test_customer_base_renders_with_design_system(client, lang):
    html = client.get(_url("pages:home", lang)).content.decode()
    head = html.split("</head>")[0]
    # Mavzu skripti birinchi stil faylidan oldin (miltillash yo'q)
    assert head.index(THEME_STORAGE_KEY) < head.index('rel="stylesheet"')
    assert 'data-theme="dark"' in html.split("<head>")[0]
    assert "prefers-color-scheme: light" in head
    order = [head.index(f"/static/{p}") for p in ("fonts/inter/inter.css", "css/tokens.css", "css/components.css", "css/site.css")]
    assert order == sorted(order)
    assert 'rel="preload" href="/static/fonts/inter/inter-latin-wght-normal.woff2" as="font"' in head
    assert ("inter-cyrillic-wght" in head) == (lang in ("ru", "uz-cyrl"))
    assert 'name="theme-color" content="#14213D"' in head
    assert "js/ui.js" in head
    # Qobiq: sarlavha, pastki menyu (5 joy), varaqlar, toast hududi, oflayn banner
    assert 'class="app-header"' in html and "data-theme-toggle" in html
    nav = re.search(r'<nav class="bottom-nav customer-nav".*?</nav>', html, re.S).group(0)
    assert nav.count("<a ") == 5 and "bottom-nav-fab" in nav
    assert 'id="lang-sheet"' in html and 'id="search-sheet"' in html
    assert "data-toast-region" in html and "data-offline-banner" in html
    assert 'id="footer-langs"' in html
    chrome = html.split('<main id="main"')[0] + nav
    assert not EMOJI_RE.search(chrome)


@pytest.mark.django_db
def test_request_form_hides_bottom_nav(client):
    html = client.get(reverse("inquiries:create")).content.decode()
    assert "customer-nav" not in html


@pytest.mark.django_db
@pytest.mark.parametrize("lang", LANGS)
def test_manager_base_renders_with_design_system(client, manager_user, lang):
    client.force_login(manager_user)
    html = client.get(_url("manager:dashboard", lang)).content.decode()
    head = html.split("</head>")[0]
    assert head.index(THEME_STORAGE_KEY) < head.index('rel="stylesheet"')
    for p in ("css/tokens.css", "css/components.css", "css/manager.css", "js/ui.js"):
        assert f"/static/{p}" in head
    nav = re.search(r'<nav class="bottom-nav manager-nav".*?</nav>', html, re.S).group(0)
    for name in ("manager:dashboard", "manager:inquiry_list", "manager:inquiry_add", "manager:order_list", "manager:more"):
        assert f'href="{_url(name, lang)}"' in nav
    assert f'class="manager-nav-settings" href="{_url("manager:settings", lang)}"' in nav  # chap menyuda (planshet, kompyuter)
    assert "topbar-bell" in html and "data-theme-toggle" in html
    assert not EMOJI_RE.search(nav + html.split("</header>")[0])


@pytest.mark.django_db
def test_manager_rail_settings_link_for_admins(client, admin_user_obj):
    client.force_login(admin_user_obj)
    html = client.get(reverse("manager:dashboard")).content.decode()
    assert f'class="manager-nav-settings" href="{reverse("manager:settings")}"' in html


@pytest.mark.django_db
def test_messages_render_as_toasts(rf, customer):
    from django.contrib.messages.storage.fallback import FallbackStorage
    from django.template.loader import render_to_string

    request = rf.get("/")
    request.session = {}
    storage = FallbackStorage(request)
    storage.add(message_levels.SUCCESS, "Saqlandi")
    storage.add(message_levels.ERROR, "Xato")
    html = render_to_string("includes/messages.html", {"messages": storage})
    assert 'class="toast toast-success" role="status"' in html
    assert 'class="toast toast-error" role="alert"' in html
    assert html.count("data-toast-close") == 2


def test_tokens_match_spec_palette():
    tokens = (STATIC / "css" / "tokens.css").read_text(encoding="utf-8")
    for value in ("--color-bg: #0B1426", "--color-primary: #FF6B35", "--color-primary-contrast: #0B1426",
                  "--color-price: #C2410C", "--color-header-bg: #14213D"):
        assert value in tokens
    assert "prefers-reduced-motion" in tokens


@pytest.mark.django_db
def test_manifest_colors_follow_tokens(client):
    from apps.mobile import views

    tokens = (STATIC / "css" / "tokens.css").read_text(encoding="utf-8")
    header = re.search(r"--color-header-bg: (#[0-9A-Fa-f]{6})", tokens).group(1)
    bg = re.search(r"--color-bg: (#[0-9A-Fa-f]{6})", tokens).group(1)  # birinchisi — qorong'i (standart)
    for name in ("mobile:manifest", "mobile:manager_manifest"):
        data = client.get(reverse(name)).json()
        assert data["theme_color"].lower() == header.lower()
        assert data["background_color"].lower() == bg.lower()
    assert views.CUSTOMER_THEME == views.MANAGER_THEME == header


def test_standalone_pages_use_new_palette():
    for rel in ("templates/mobile/offline.html", "templates/500.html"):
        html = (settings.BASE_DIR / rel).read_text(encoding="utf-8")
        assert "#14213D" in html and "_standalone_style.html" in html
    style = (settings.BASE_DIR / "templates/mobile/_standalone_style.html").read_text(encoding="utf-8")
    assert "#FF6B35" in style and "zap.theme" in style and "prefers-reduced-motion" in style


def test_font_files_and_unicode_ranges():
    css = (STATIC / "fonts" / "inter" / "inter.css").read_text(encoding="utf-8")
    assert css.count("@font-face") == 4 and css.count("font-display:swap") == 4
    assert css.count("font-weight:400 700") == 4  # bitta o'zgaruvchan fayl — barcha qalinliklar
    # Kirill-ext (ў қ ғ ҳ) va lotin (o‘ ʼ) diapazonlari
    assert "U+0460-052F" in css and "U+02BB-02BC" in css and "U+2000-206F" in css
    for subset in ("latin", "latin-ext", "cyrillic", "cyrillic-ext"):
        assert (STATIC / "fonts" / "inter" / f"inter-{subset}-wght-normal.woff2").is_file()


def test_motion_respects_reduced_motion():
    css = (STATIC / "css" / "components.css").read_text(encoding="utf-8")
    assert "@view-transition { navigation: auto; }" in css
    assert css.count("prefers-reduced-motion") >= 1
    # backdrop-filter hech qachon animatsiya/transition qilinmaydi
    assert not re.search(r"transition[^;]*backdrop-filter", css)


# --- Telegram Mini App kontrast yordamchisi (contrast.js) ----------------------------------
def test_contrast_helper_node_script():
    """`scripts/contrast_test.mjs`: WCAG formulasi va Telegram mavzusini moslash doim AA ga javob beradi."""
    import shutil
    import subprocess

    node = shutil.which("node")
    if not node:
        pytest.skip("node o'rnatilmagan")
    script = settings.BASE_DIR.parent / "scripts" / "contrast_test.mjs"
    result = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr


def test_tgapp_loads_contrast_helper_first(client):
    from django.template.loader import render_to_string

    html = render_to_string("includes/tg_head.html", {"TG_MINI_APP": True})
    assert html.index("js/contrast.js") < html.index("js/tgapp.js")
