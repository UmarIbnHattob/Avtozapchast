"""Kategoriyalar daraxti: ma'lumotlar, seed (idempotent, eski slug lar), daraxt yordamchilari, qidiruv, admin."""

import io
import re

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.template import Context, Template
from django.urls import reverse
from django.utils import translation

from apps.catalog.category_tree import CATEGORY_TREE, LEGACY_NAMES, LEGACY_SLUGS, iter_nodes
from apps.catalog.models import Brand, Category, CategoryIcon, Part
from apps.catalog.seeding import merge_keywords, seed_category_tree
from apps.catalog.services import match_categories, matched_category_ids, search_parts

pytestmark = pytest.mark.django_db

NODES = list(iter_nodes())


@pytest.fixture(autouse=True)
def _uz():
    translation.activate("uz")
    yield
    translation.activate("uz")


@pytest.fixture
def tree(db):
    seed_category_tree()
    return {c.slug: c for c in Category.objects.all()}


@pytest.fixture
def brand(db):
    return Brand.objects.create(name="Michelin")


def make_part(brand, number, name, slug=None, show=True):
    category = Category.objects.get(slug=slug) if slug else None
    return Part.objects.create(brand=brand, number=number, name=name, category=category, show_in_catalog=show)


# --- Ma'lumotlar ------------------------------------------------------------------------------------


def test_tree_data_is_complete_and_valid():
    slugs = [n.slug for n, *_ in NODES]
    assert len(slugs) == len(set(slugs)) and len(slugs) >= 200
    assert 15 <= len(CATEGORY_TREE) <= 20
    assert max(level for *_, level, _order in NODES) <= 2
    icons = set(CategoryIcon.values)
    cyrillic = re.compile(r"[а-яёўқғҳА-ЯЁЎҚҒҲ]")
    for node, _parent, level, _order in NODES:
        assert re.fullmatch(r"[a-z0-9-]+", node.slug)
        assert all((node.uz, node.uz_cyrl, node.ru, node.en))
        assert not cyrillic.search(node.uz + node.en + node.keywords_uz + node.keywords_en), node.slug
        assert cyrillic.search(node.uz_cyrl) and cyrillic.search(node.ru), node.slug
        # O'zbek lotinida faqat to'g'ri tutuq belgilari: ‘ (U+2018) va ’ (U+2019)
        assert not re.search(r"['`ʻʼ]", node.uz + node.keywords_uz), node.slug
        if level == 0:
            assert node.icon in icons, node.slug
        else:
            assert not node.icon
    required = {
        "tyres", "tyres-winter", "tyres-truck", "inner-tubes", "rims-alloy", "rims-steel", "wheel-bolts-nuts",
        "spare-wheel", "pistons-rings", "engine-gaskets", "oil-seals", "timing-belts", "engine-mounts",
        "turbochargers", "spark-plugs", "ignition-coils", "glow-plugs", "fuel-pumps", "fuel-injectors",
        "gas-cylinders", "gas-reducers", "oil-filters", "cabin-filters", "engine-oil", "antifreeze", "radiators",
        "water-pumps", "mufflers", "oxygen-sensors", "clutch-kits", "cv-joints", "shock-absorbers",
        "silent-blocks", "leaf-springs", "steering-racks", "tie-rod-ends", "brake-pads", "brake-calipers",
        "brake-chambers", "batteries", "alternators", "starters", "headlights", "fog-lights", "bumpers",
        "windscreens", "seat-covers", "airbags", "ac-compressors", "heater-cores", "wiper-blades",
        "fifth-wheels", "air-dryers", "jacks", "fire-extinguishers",
    }
    assert required <= set(slugs)
    # Salon filtri faqat Filtrlar guruhida (takrorlanmaydi)
    parents = {n.slug: p.slug if p else None for n, p, *_ in NODES}
    assert parents["cabin-filters"] == "filters"


def test_legacy_mapping_targets_exist():
    slugs = {n.slug for n, *_ in NODES}
    assert set(LEGACY_SLUGS.values()) <= slugs
    assert set(LEGACY_NAMES) == set(LEGACY_SLUGS)


# --- Seed ---------------------------------------------------------------------------------------------


def test_seed_creates_tree_with_translations(tree):
    assert len(tree) == len(NODES)
    tyres = tree["tyres"]
    assert (tyres.name_uz, tyres.name_uz_cyrl, tyres.name_ru, tyres.name_en) == (
        "Avtomobil shinalari", "Автомобиль шиналари", "Автомобильные шины", "Car tyres",
    )
    assert "balon" in tyres.keyword_list("uz") and "резина" in tyres.keyword_list("ru")
    assert "балон" in tyres.keyword_list("uz-cyrl")  # lotindan avtomatik
    assert tree["tyres-winter"].parent_id == tyres.pk and tree["tyres-winter"].level == 2
    assert tree["tyres-wheels"].level == 0 and tree["tyres-wheels"].icon == "circle-dot"
    assert tree["tyres-winter"].icon == "" and tree["tyres-winter"].icon_name == "circle-dot"
    assert tree["engine"].sort_order < tree["brakes"].sort_order
    # tree_path tartibi — chuqurlik bo'yicha (ota → bolalar)
    ordered = list(Category.objects.values_list("slug", flat=True))
    assert ordered[:3] == ["tyres-wheels", "tyres", "tyres-summer"]


def test_seed_is_idempotent_and_updates_by_slug(tree):
    out = io.StringIO()
    call_command("seed_categories", stdout=out)
    assert "+0 yangi, 0 yangilandi" in out.getvalue()
    assert Category.objects.count() == len(NODES)
    # Admin nomni o'zgartirdi, kalit so'z qo'shdi
    Category.objects.filter(slug="tyres").update(name_uz="Balonlar", keywords_uz="balon, zor balon")
    seed_category_tree(keep_edits=True)
    tyres = Category.objects.get(slug="tyres")
    assert tyres.name_uz == "Balonlar"  # tahrir saqlandi
    assert "zor balon" in tyres.keywords_uz and "pokrishka" in tyres.keywords_uz  # birlashtirildi
    seed_category_tree()  # to'liq sinxronlash: nom qaytariladi, qo'shilgan kalit so'z qoladi
    tyres.refresh_from_db()
    assert tyres.name_uz == "Avtomobil shinalari" and "zor balon" in tyres.keywords_uz


def test_seed_never_deletes_and_prune_deactivates_only_empty(tree, brand):
    custom_empty = Category.objects.create(name_uz="Eski", slug="old-custom")
    custom_used = Category.objects.create(name_uz="Ishlatilgan", slug="used-custom")
    make_part(brand, "X1", "Something", "used-custom")
    seed_category_tree()
    assert Category.objects.filter(slug__in=["old-custom", "used-custom"], is_active=True).count() == 2
    out = io.StringIO()
    call_command("seed_categories", "--prune", stdout=out)
    custom_empty.refresh_from_db()
    custom_used.refresh_from_db()
    assert not custom_empty.is_active and custom_used.is_active
    assert Category.objects.filter(slug="old-custom").exists()
    assert "1 faolsizlantirildi" in out.getvalue()


def test_legacy_slug_renamed_in_place_keeps_parts_and_price_rules(brand):
    from apps.suppliers.models import PriceRule

    old = Category.objects.create(
        name_uz="G‘ildiraklar va disklar", name_uz_cyrl="Ғилдираклар ва дисклар", name_ru="Колёса и диски",
        name_en="Wheels", slug="wheels", sort_order=150,
    )
    part = make_part(brand, "W1", "Disk R17", "wheels")
    rule = PriceRule.objects.create(name="Wheels", category=old, markup_percent=10)
    seed_category_tree(keep_edits=True)
    new = Category.objects.get(slug="tyres-wheels")
    assert new.pk == old.pk and not Category.objects.filter(slug="wheels").exists()
    assert new.name_uz == "Shinalar va disklar"  # eski versiya nomi (admin tegmagan) yangilandi
    part.refresh_from_db()
    rule.refresh_from_db()
    assert part.category_id == new.pk and rule.category_id == new.pk
    assert new.children.count() == 7


def test_legacy_slug_merged_when_both_exist(tree, brand):
    from apps.suppliers.models import PriceRule

    old = Category.objects.create(name_uz="G‘ildiraklar", slug="wheels")
    part = make_part(brand, "W2", "Disk", "wheels")
    rule = PriceRule.objects.create(name="Wheels", category=old, markup_percent=10)
    seed_category_tree()
    old.refresh_from_db()
    part.refresh_from_db()
    rule.refresh_from_db()
    assert not old.is_active
    assert part.category.slug == "tyres-wheels" and rule.category.slug == "tyres-wheels"


def test_seed_reference_runs_category_tree(db):
    call_command("seed_reference", "--only", "categories", stdout=io.StringIO())
    assert Category.objects.filter(slug="brake-pads", parent__slug="brakes").exists()


def test_merge_keywords():
    assert merge_keywords("a, b", "B, c,, ", " a ") == "a, b, c"


# --- Model ---------------------------------------------------------------------------------------------


def test_clean_rejects_cycles_and_too_deep(tree):
    group, child, leaf = tree["tyres-wheels"], tree["tyres"], tree["tyres-winter"]
    group.parent = leaf
    with pytest.raises(ValidationError):
        group.clean()
    extra = Category(name_uz="4-daraja", slug="level-4", parent=leaf)
    with pytest.raises(ValidationError):
        extra.clean()
    group.refresh_from_db()
    # Butun guruhni boshqa guruh ichiga ko'chirish ham 3 darajadan oshadi
    group.parent = tree["engine"]
    with pytest.raises(ValidationError):
        group.clean()
    assert child.ancestors() == [group]


def test_moving_category_updates_descendant_paths(tree):
    timing = tree["timing"]
    timing.parent = tree["transmission"]
    timing.save()
    belt = Category.objects.get(slug="timing-belts")
    assert belt.tree_path.startswith(Category.objects.get(slug="transmission").tree_path)
    assert belt.level == 2 and [c.slug for c in belt.breadcrumbs()] == ["transmission", "timing", "timing-belts"]


def test_breadcrumbs_url_and_descendants(tree):
    leaf = Category.objects.select_related("parent__parent").get(slug="brake-chambers")
    assert [c.slug for c in leaf.ancestors()] == ["brakes", "air-brakes"]
    assert [c.slug for c in leaf.breadcrumbs()][-1] == "brake-chambers"
    assert leaf.root.slug == "brakes" and leaf.icon_name == "disc"
    assert leaf.get_absolute_url() == reverse("catalog:list") + "?category=brake-chambers"
    brakes = tree["brakes"]
    ids = brakes.descendant_ids()
    assert leaf.pk in ids and brakes.pk in ids and tree["engine"].pk not in ids
    assert brakes.pk not in brakes.descendant_ids(include_self=False)


def test_tree_helper_counts_and_filters(tree, brand):
    make_part(brand, "T1", "Pilot Sport 4", "tyres-summer")
    make_part(brand, "T2", "X-Ice", "tyres-winter")
    make_part(brand, "T3", "Hidden", "tyres-winter", show=False)
    make_part(brand, "P1", "Pads", "brake-pads")
    Category.objects.filter(slug="tyres-suv").update(is_active=False)

    groups = Category.objects.tree()
    by_slug = {g.slug: g for g in groups}
    assert len(groups) == len(CATEGORY_TREE)
    wheels = by_slug["tyres-wheels"]
    assert wheels.part_count == 2 and wheels.own_part_count == 0 and wheels.depth == 1
    tyres = next(c for c in wheels.subcategories if c.slug == "tyres")
    assert tyres.part_count == 2 and tyres.depth == 2
    assert "tyres-suv" not in [c.slug for c in tyres.subcategories]  # faolsiz
    assert by_slug["brakes"].part_count == 1 and by_slug["engine"].part_count == 0

    only = Category.objects.tree(only_with_parts=True)
    assert [g.slug for g in only] == ["tyres-wheels", "brakes"]
    assert [c.slug for c in only[0].subcategories] == ["tyres"]
    assert [c.slug for c in only[0].subcategories[0].subcategories] == ["tyres-summer", "tyres-winter"]

    flat = Category.objects.tree(max_depth=1)
    assert all(g.subcategories == [] for g in flat)


def test_category_tree_tag(tree, brand):
    make_part(brand, "T1", "Pilot", "tyres-summer")
    html = Template(
        "{% load catalog_tags %}{% category_tree only_with_parts=True as groups %}"
        "{% for g in groups %}[{{ g.slug }}:{{ g.part_count }}:{{ g.icon_name }}"
        "{% for c in g.subcategories %}<{{ c.slug }}>{% endfor %}]{% endfor %}"
        "{% category_breadcrumbs cat as crumbs %}{% for name, url in crumbs %}/{{ name }}{% endfor %}"
        "{% suggested_categories 'balon' as cats %}{% for c in cats %}?{{ c.slug }}{% endfor %}"
    ).render(Context({"cat": tree["tyres-summer"]}))
    assert html.startswith("[tyres-wheels:1:circle-dot<tyres>]")
    assert "/Shinalar va disklar/Avtomobil shinalari/Yozgi shinalar" in html
    assert "?tyres-wheels" in html


# --- Qidiruv --------------------------------------------------------------------------------------------


@pytest.fixture
def stocked(tree, brand):
    return {
        "tyre": make_part(brand, "MI-001", "Pilot Sport 4 225/45 R17", "tyres-summer"),
        "pads": make_part(brand, "BP-002", "Front set", "brake-pads"),
        "disc": make_part(brand, "BD-003", "Front rotor", "brake-discs"),
        "plug": make_part(brand, "SP-004", "Iridium IK20", "spark-plugs"),
    }


@pytest.mark.parametrize(
    "query, expected",
    [
        ("balon", {"tyre"}),
        ("Балон", {"tyre"}),
        ("резина", {"tyre"}),
        ("pokrishka", {"tyre"}),
        ("kolodka", {"pads"}),
        ("колодки", {"pads"}),
        ("tormoz kolodkasi", {"pads"}),
        ("tormoz", {"pads", "disc"}),
        ("svecha", {"plug"}),
        ("свечи", {"plug"}),
        ("spark plugs", {"plug"}),
        ("Iridium", {"plug"}),  # nomi bo'yicha (avvalgidek)
        ("zapchast", set()),
    ],
)
def test_search_parts_by_category_names_and_keywords(stocked, query, expected):
    found = set(search_parts(query, Part.objects.all()).values_list("pk", flat=True))
    assert found == {stocked[k].pk for k in expected}


def test_search_respects_inactive_categories(stocked):
    Category.objects.filter(slug="tyres-wheels").update(is_active=False)
    Category.objects.filter(slug="tyres").update(is_active=False)
    from apps.catalog.services import clear_category_search_index

    clear_category_search_index()
    assert "tyres" not in {c.slug for c in match_categories("balon")}


def test_match_categories_suggestions(tree):
    assert [c.slug for c in match_categories("kolodka")] == ["brake-pads"]
    assert [c.slug for c in match_categories("metan ballon")] == ["gas-cylinders"]
    assert [c.slug for c in match_categories("podushka dvigatelya")][0] == "engine-mounts"
    assert match_categories("Bosch") == [] and match_categories("ab") == []
    assert matched_category_ids("diska") >= {tree["rims"].pk, tree["rims-alloy"].pk}


def test_index_refreshes_when_category_changes(tree):
    assert match_categories("qaynoqshina") == []
    leaf = Category.objects.get(slug="tyres-winter")
    leaf.keywords_uz = "qaynoqshina"
    leaf.save()
    assert [c.slug for c in match_categories("qaynoqshina")] == ["tyres-winter"]


def test_catalog_views_use_category_tree_and_suggestions(client, stocked):
    response = client.get(reverse("catalog:list"), {"category": "tyres-wheels"})
    assert {p.pk for p in response.context["parts"]} == {stocked["tyre"].pk}
    response = client.get(reverse("catalog:list"), {"category": "brakes"})
    assert {p.pk for p in response.context["parts"]} == {stocked["pads"].pk, stocked["disc"].pk}
    response = client.get(reverse("catalog:search"), {"q": "balon"})
    assert [p.pk for p in response.context["results"]] == [stocked["tyre"].pk]
    assert [c.slug for c in response.context["suggested_categories"]] == ["tyres-wheels", "tyres"]


def test_assistant_suggestions_match_categories(stocked):
    from apps.assistant.normalize import catalog_suggestions

    _normalized, parts = catalog_suggestions("orqa balon kerak")
    assert [p.pk for p in parts] == [stocked["tyre"].pk]


# --- Admin ---------------------------------------------------------------------------------------------


def test_category_admin_changelist_and_search(admin_client, tree):
    url = reverse("admin:catalog_category_changelist")
    response = admin_client.get(url)
    assert response.status_code == 200
    html = response.content.decode()
    assert "<strong>Shinalar va disklar</strong>" in html and "└ Avtomobil shinalari" in html
    response = admin_client.get(url, {"q": "pokrishka"})
    assert response.status_code == 200 and "Avtomobil shinalari" in response.content.decode()
    response = admin_client.get(url, {"group": tree["brakes"].pk})
    assert response.status_code == 200 and "Tormoz kolodkalari" in response.content.decode()
    assert admin_client.get(reverse("admin:catalog_category_change", args=[tree["tyres"].pk])).status_code == 200
