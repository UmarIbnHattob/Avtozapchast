"""Tezlik: so'rovlar soni, sahifa bo'laklari keshi, siqilgan statik fayllar, kesh sarlavhalari, oldindan yuklash."""

import json
import re

import pytest
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.urls import reverse
from django.utils import translation

from apps.catalog.models import Brand, Category, Part
from apps.core.storage import MinifiedManifestStaticFilesStorage, minify, should_minify


@pytest.fixture(autouse=True)
def _default_language():
    """Boshqa testdagi so'rov tilni o'zgartirib qoldirsa, reverse() til prefiksi bilan qaytadi — har test "uz" dan boshlanadi."""
    translation.activate("uz")
    yield
    translation.activate("uz")


@pytest.fixture
def catalog(db):
    group = Category.objects.create(name="Tormoz", slug="perf-brakes", icon="disc")
    subs = [Category.objects.create(name=f"Kolodka {i}", slug=f"perf-pads-{i}", parent=group) for i in range(6)]
    brand = Brand.objects.create(name="PerfBrand")
    parts = [
        Part.objects.create(brand=brand, number=f"PF-1000{i}", name=f"Qism {i}", category=sub, show_in_catalog=True)
        for i, sub in enumerate(subs)
    ]
    return group, subs, parts


def test_query_count_does_not_grow_with_parts(client, catalog, django_assert_max_num_queries):
    """Har bir karta uchun alohida so'rov (N+1) bo'lmasin: 6 ta qism, 6 ta turli ichki kategoriya."""
    with django_assert_max_num_queries(12):
        assert client.get(reverse("catalog:list")).status_code == 200
    with django_assert_max_num_queries(12):
        assert client.get(reverse("pages:home")).status_code == 200


def test_category_tree_uses_two_queries_and_links_parents(catalog, django_assert_num_queries):
    with django_assert_num_queries(2):
        tree = Category.objects.tree()
        group = next(g for g in tree if g.slug == "perf-brakes")
        assert [s.icon_name for s in group.subcategories] == ["disc"] * 6


def test_cached_catalog_tree_is_refreshed_immediately(client, catalog):
    """Bo'lak keshda turadi, lekin qism yoki kategoriya o'zgarsa mijoz yangisini darhol ko'radi."""
    group, subs, parts = catalog
    url = reverse("catalog:list")
    assert "Kolodka 0" in client.get(url).content.decode()
    subs[0].name = subs[0].name_uz = "Yangi nom"
    subs[0].save()
    html = client.get(url).content.decode()
    assert "Yangi nom" in html and "Kolodka 0<" not in html
    tree = html[html.index('class="cat-tree"'):html.index("</nav>", html.index('class="cat-tree"'))]
    assert "Kolodka 5" in tree
    parts[5].show_in_catalog = False
    parts[5].save()
    html = client.get(url).content.decode()
    tree = html[html.index('class="cat-tree"'):html.index("</nav>", html.index('class="cat-tree"'))]
    assert "Kolodka 5" not in tree


def test_cached_fragments_are_per_language_and_category(client, catalog):
    group, subs, _parts = catalog
    url = reverse("catalog:list")
    uz, ru = client.get(url).content.decode(), client.get("/ru" + url).content.decode()
    assert f'href="{url}?category=perf-brakes"' in uz and f'href="/ru{url}?category=perf-brakes"' in ru
    current = client.get(url, {"category": subs[1].slug}).content.decode()
    assert re.search(rf'category={subs[1].slug}" aria-current="page"', current)
    assert not re.search(rf'category={subs[1].slug}" aria-current="page"', client.get(url).content.decode())


def test_minify_only_own_sources():
    assert should_minify("css/site.css") and should_minify("js/ui.js")
    assert not should_minify("js/htmx.min.js") and not should_minify("admin/css/base.css")
    assert minify("a.css", "/* izoh */ a { width: calc(100% - 2 * 8px); }") == "a{width:calc(100% - 2 * 8px)}"
    assert "izoh" not in minify("a.js", "// izoh\nvar a = 1;\n")


def test_storage_writes_minified_hashed_and_brotli(tmp_path):
    source = FileSystemStorage(location=tmp_path / "src")
    text = "/* uzun izoh */\n" + "\n".join(f".klass-{i} {{ color : red ; }}" for i in range(200))
    source.save("css/x.css", ContentFile(text.encode()))
    target = MinifiedManifestStaticFilesStorage(location=tmp_path / "out", base_url="/static/")
    target.save("css/x.css", ContentFile(text.encode()))
    list(target.post_process({"css/x.css": (source, "css/x.css")}))
    hashed = target.hashed_files["css/x.css"]
    out = (tmp_path / "out" / hashed).read_text()
    assert "izoh" not in out and ".klass-0{color:red}" in out
    assert (tmp_path / "out" / (hashed + ".br")).is_file() and (tmp_path / "out" / (hashed + ".gz")).is_file()


def test_caddy_cache_rules_do_not_override_each_other():
    """Shartsiz `header Cache-Control` xeshlangan fayllar qoidasini bosib ketardi (1 yil o'rniga 1 kun)."""
    caddy = (settings.REPO_DIR / "docker" / "caddy" / "site.caddy").read_text(encoding="utf-8")
    assert not re.search(r"^\s*header Cache-Control", caddy, re.M)
    assert 'header @hashed Cache-Control "public, max-age=31536000, immutable"' in caddy
    assert 'header @part_image Cache-Control "public, max-age=31536000, immutable"' in caddy


@pytest.mark.django_db
@pytest.mark.parametrize("prefix", ["", "/ru"])
def test_speculation_rules_only_safe_pages(client, prefix):
    html = client.get(prefix + "/").content.decode()
    rules = json.loads(re.search(r'<script type="speculationrules">(.*?)</script>', html, re.S).group(1))
    text = json.dumps(rules)
    assert f'"{prefix}/katalog/*"' in text
    for unsafe in ("kirish", "kabinet", "garaj", "manager", "ilova", "buyurtma"):
        assert unsafe not in text
    assert "speculationrules" not in client.get(prefix + "/manager/kirish/", follow=True).content.decode()
