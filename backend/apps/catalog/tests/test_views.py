import pytest
from django.urls import reverse
from django.utils import translation

from apps.catalog.models import Brand, Category, Part, PartCross
from apps.customers.middleware import SESSION_KEY
from apps.customers.models import GarageVehicle

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _default_language():
    translation.activate("uz")
    yield
    translation.activate("uz")


def ids(response):
    return {p.pk for p in response.context["parts"]}


def test_list_shows_only_catalog_parts(client, catalog_part, other_part):
    hidden = Part.objects.create(brand=catalog_part.brand, number="111", name="Hidden")
    response = client.get(reverse("catalog:list"))
    assert response.status_code == 200
    assert ids(response) == {catalog_part.pk, other_part.pk}
    assert hidden.pk not in ids(response)
    html = response.content.decode()
    assert catalog_part.get_absolute_url() in html
    from django.utils import translation

    with translation.override("uz"):
        som_label = translation.gettext("%(amount)s so'm") % {"amount": ""}
        assert translation.gettext("Price on request") in html or som_label.strip() in html


def test_list_filter_by_vehicle_params(client, catalog_part, other_part, make_model):
    make, model = make_model
    response = client.get(reverse("catalog:list"), {"make": make.pk, "model": model.pk, "year": 2015})
    assert ids(response) == {catalog_part.pk}
    assert response.context["vehicle_label"] == "Toyota Land Cruiser 200 2015"
    # Yil mos emas
    response = client.get(reverse("catalog:list"), {"make": make.pk, "model": model.pk, "year": 2005})
    assert ids(response) == set()


def test_list_filter_garage_logged_in_and_all(client, customer, catalog_part, other_part, make_model):
    make, model = make_model
    GarageVehicle.objects.create(customer=customer, make=make, model=model, year=2012, is_primary=True)
    session = client.session
    session[SESSION_KEY] = customer.pk
    session.save()
    response = client.get(reverse("catalog:list"))
    assert ids(response) == {catalog_part.pk}
    assert "all=1" in response.context["all_url"]
    response = client.get(reverse("catalog:list"), {"all": "1"})
    assert ids(response) == {catalog_part.pk, other_part.pk}
    # Filtr shaklida "Barcha markalar" tanlangan
    response = client.get(reverse("catalog:list"), {"make": ""})
    assert ids(response) == {catalog_part.pk, other_part.pk}


def test_list_anonymous_page_allows_js_redirect(client, catalog_part):
    html = client.get(reverse("catalog:list")).content.decode()
    assert "data-catalog-page" in html
    assert "data-no-garage-redirect" not in html
    html = client.get(reverse("catalog:list") + "?all=1").content.decode()
    assert "data-no-garage-redirect" in html


def test_list_filters_category_type_q(client, catalog_part, other_part):
    from apps.vehicles.models import VehicleType

    cat = Category.objects.create(name="Tormoz", slug="tormoz")
    truck = VehicleType.objects.get(code="truck") if VehicleType.objects.filter(code="truck").exists() else VehicleType.objects.first()
    catalog_part.category = cat
    catalog_part.save()
    other_part.vehicle_type = truck
    other_part.save()
    assert ids(client.get(reverse("catalog:list"), {"category": "tormoz"})) == {catalog_part.pk}
    assert ids(client.get(reverse("catalog:list"), {"type": truck.code})) == {other_part.pk}
    assert ids(client.get(reverse("catalog:list"), {"q": "Bosch"})) == {other_part.pk}


def test_list_pagination(client, catalog_part):
    for i in range(30):
        Part.objects.create(brand=catalog_part.brand, number=f"X{i:04d}", name=f"Part {i}", show_in_catalog=True)
    response = client.get(reverse("catalog:list"))
    assert len(response.context["parts"]) == 24
    response = client.get(reverse("catalog:list"), {"page": 2})
    assert len(response.context["parts"]) == 7


def test_part_detail(client, catalog_part, other_part):
    PartCross.objects.create(part=catalog_part, analog=other_part)
    response = client.get(catalog_part.get_absolute_url())
    assert response.status_code == 200
    html = response.content.decode()
    assert catalog_part.number in html
    assert "Land Cruiser 200" in html
    assert other_part.number in html  # analog


def test_part_detail_wrong_slug_redirects(client, catalog_part):
    url = reverse("catalog:part", kwargs={"pk": catalog_part.pk, "slug": "wrong"})
    response = client.get(url)
    assert response.status_code == 301
    assert response["Location"] == catalog_part.get_absolute_url()


def test_part_detail_hidden_404(client):
    part = Part.objects.create(brand=Brand.objects.create(name="X"), number="1234", name="Hidden")
    assert client.get(part.get_absolute_url()).status_code == 404


def test_search_by_number(client, catalog_part, other_part):
    PartCross.objects.create(part=catalog_part, analog=other_part)
    response = client.get(reverse("catalog:search"), {"q": "04465 60320"})
    assert response.status_code == 200
    assert response.context["by_number"]
    assert {p.pk for p in response.context["results"]} == {catalog_part.pk, other_part.pk}


def test_search_unknown_number_redirects_to_request(client):
    response = client.get(reverse("catalog:search"), {"q": "90915-YZZE1"}, follow=True)
    assert response.redirect_chain[0][0] == reverse("inquiries:create") + "?number=90915-YZZE1"
    assert response.context["formset"].forms[0].initial["part_number"] == "90915-YZZE1"
    assert list(response.context["messages"])


def test_search_by_name(client, catalog_part):
    response = client.get(reverse("catalog:search"), {"q": "tormoz"})
    assert [p.pk for p in response.context["results"]] == [catalog_part.pk]
    response = client.get(reverse("catalog:search"), {"q": "nimadir"})
    assert response.status_code == 200
    assert response.context["results"] == []
    assert client.get(reverse("catalog:search")).status_code == 200


# --- Qidiruv: raqam/matn evristikasi, garaj filtri, sahifalash -------------------------------


@pytest.mark.parametrize("query", ["amortizator 2015", "W211", "2015", "Camry 2.0 kolodka"])
def test_search_text_with_digits_is_not_a_number(client, query):
    """Raqamli oddiy matn qism raqami deb hisoblanmaydi: ustaga yo'naltirilmaydi, nomi bilan so'rov taklif etiladi."""
    response = client.get(reverse("catalog:search"), {"q": query})
    assert response.status_code == 200
    assert response.context["results"] == []
    assert not response.context["by_number"]
    html = response.content.decode()
    assert "?name=" in html
    assert "?number=" not in html


def test_looks_like_number():
    from apps.catalog.views import looks_like_number

    assert looks_like_number("04465-60320")
    assert looks_like_number("90915YZZE1")
    assert not looks_like_number("04465 60320")
    assert not looks_like_number("W211")
    assert not looks_like_number("amortizator 2015")
    assert not looks_like_number("tormoz")


def test_search_number_with_spaces_found_in_catalogue(client, catalog_part):
    # Bo'shliq bilan yozilgan, lekin katalogdagi raqamga aniq mos keladi
    response = client.get(reverse("catalog:search"), {"q": "04465 60320"})
    assert response.context["by_number"]
    assert [p.pk for p in response.context["results"]] == [catalog_part.pk]


def test_search_applies_vehicle_filter(client, catalog_part, other_part, make_model):
    make, model = make_model
    other_part.name = "Old brake pads"
    other_part.save()
    # Filtrsiz — ikkalasi
    response = client.get(reverse("catalog:search"), {"q": "old"})
    assert {p.pk for p in response.context["results"]} == {catalog_part.pk, other_part.pk}
    # GET dagi (brauzer garaji) avtomobil bo'yicha — faqat mos qism, "Barcha qismlar" havolasi bilan
    response = client.get(reverse("catalog:search"), {"q": "old", "make": make.pk, "model": model.pk, "year": 2015})
    assert [p.pk for p in response.context["results"]] == [catalog_part.pk]
    html = response.content.decode()
    assert "data-show-all" in html
    assert "all=1" in response.context["all_url"] and "q=old" in response.context["all_url"]
    # ?all=1 — filtr o'chiriladi
    response = client.get(reverse("catalog:search"), {"q": "old", "all": "1"})
    assert len(response.context["results"]) == 2


def test_search_uses_server_garage_for_logged_in(client, customer, catalog_part, other_part, make_model):
    make, model = make_model
    other_part.name = "Old brake pads"
    other_part.save()
    GarageVehicle.objects.create(customer=customer, make=make, model=model, year=2015, is_primary=True)
    session = client.session
    session[SESSION_KEY] = customer.pk
    session.save()
    response = client.get(reverse("catalog:search"), {"q": "old"})
    assert [p.pk for p in response.context["results"]] == [catalog_part.pk]
    assert response.context["vehicle"]["make"] == make


def test_search_number_not_fitting_vehicle_shows_all_link(client, other_part, make_model):
    """Aniq raqam topilgan, lekin tanlangan avtomobilga mos emas — ustaga yo'naltirilmaydi, "Barcha qismlar" taklif etiladi."""
    make, _model = make_model
    response = client.get(reverse("catalog:search"), {"q": other_part.number, "make": make.pk})
    assert response.status_code == 200
    assert response.context["results"] == []
    assert response.context["has_unfiltered"]
    assert response.context["all_url"] in response.content.decode().replace("&amp;", "&")


def test_search_is_paginated(client):
    from apps.catalog.views import PAGE_SIZE

    brand = Brand.objects.create(name="ZZ")
    for i in range(PAGE_SIZE + 5):
        Part.objects.create(brand=brand, number=f"ZZQA{i:04d}", name=f"Zzqa part {i}", show_in_catalog=True)
    response = client.get(reverse("catalog:search"), {"q": "zzqa part"})
    assert len(response.context["results"]) == PAGE_SIZE
    assert response.context["page_obj"].paginator.count == PAGE_SIZE + 5
    assert 'rel="next"' in response.content.decode()
    response = client.get(reverse("catalog:search"), {"q": "zzqa part", "page": 2})
    assert len(response.context["results"]) == 5
