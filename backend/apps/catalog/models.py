"""Qismlar katalogi — ilgari topilgan qismlar xotirasi va yordamchi katalog.

Kalit: `brand + number_clean` (bir raqam turli ishlab chiqaruvchida turli qism bo'lishi mumkin).
"""

import logging
from typing import NamedTuple

from django.contrib.postgres.indexes import GinIndex
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Count, Q
from django.urls import reverse
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from apps.core.utils import clean_part_number
from apps.vehicles.models import Make, Modification, VehicleModel, VehicleType

from . import images as image_pipeline

logger = logging.getLogger(__name__)


class Brand(models.Model):
    name = models.CharField(_("name"), max_length=100, unique=True)
    is_original = models.BooleanField(
        _("original manufacturer (OEM)"), default=False,
        help_text=_("For example Toyota, Mercedes-Benz. Aftermarket brands (Bosch, Mann) — off."),
    )

    class Meta:
        ordering = ["name"]
        verbose_name = _("brand")
        verbose_name_plural = _("brands")

    def __str__(self):
        return self.name


class CategoryIcon(models.TextChoices):
    """Lucide ikonkalari (design-system.md §2.4). Yangi nom qo'shilsa — ikonkalar spraytiga ham qo'shilsin."""

    CIRCLE_DOT = "circle-dot", _("Tyre / wheel (circle-dot)")
    COG = "cog", _("Engine (cog)")
    ZAP = "zap", _("Ignition (zap)")
    FUEL = "fuel", _("Fuel (fuel)")
    FILTER = "filter", _("Filter (filter)")
    DROPLET = "droplet", _("Oil, fluid (droplet)")
    THERMOMETER = "thermometer", _("Cooling (thermometer)")
    WIND = "wind", _("Exhaust (wind)")
    SETTINGS = "settings", _("Transmission (settings)")
    MOVE_VERTICAL = "move-vertical", _("Suspension (move-vertical)")
    LIFE_BUOY = "life-buoy", _("Steering (life-buoy)")
    DISC = "disc", _("Brakes (disc)")
    BATTERY = "battery", _("Electrical (battery)")
    LIGHTBULB = "lightbulb", _("Lighting (lightbulb)")
    CAR = "car", _("Body, car (car)")
    ARMCHAIR = "armchair", _("Interior (armchair)")
    FAN = "fan", _("Climate (fan)")
    CLOUD_RAIN = "cloud-rain", _("Wipers (cloud-rain)")
    TRUCK = "truck", _("Truck (truck)")
    WRENCH = "wrench", _("Tools (wrench)")
    GAUGE = "gauge", _("Gauge (gauge)")
    SHIELD = "shield", _("Protection (shield)")
    LAYERS = "layers", _("Layers (layers)")
    PACKAGE = "package", _("Other (package)")


DEFAULT_CATEGORY_ICON = CategoryIcon.PACKAGE.value
CATEGORY_MAX_DEPTH = 3  # Guruh → Kategoriya → Subkategoriya


class CategoryQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def roots(self):
        return self.filter(parent__isnull=True)

    def tree(self, *, only_with_parts: bool = False, include_inactive: bool = False, max_depth: int | None = None):
        """Yuqori guruhlar ro'yxati; har bir tugunda `.subcategories` (bolalar ro'yxati), `.part_count`
        (katalogda ko'rinadigan qismlar soni, bolalari bilan birga) va `.own_part_count`.

        only_with_parts=True — qismi yo'q tugunlar tushirib qoldiriladi. max_depth=1 — faqat guruhlar.
        Jami 2 ta so'rov."""
        # Uzun matnlar (4 tildagi kalit so'zlar va tavsif) daraxtga kerak emas — bazadan o'qilmaydi
        heavy = [f.name for f in self.model._meta.concrete_fields if f.name.startswith(("keywords", "description"))]
        nodes = list(self.order_by("sort_order", "pk").defer(*heavy))
        by_id = {node.pk: node for node in nodes}
        for node in nodes:
            if node.parent_id in by_id:
                node.parent = by_id[node.parent_id]  # icon_name / breadcrumbs qo'shimcha so'rov qilmasin
        counts = dict(
            Part.objects.filter(show_in_catalog=True, category__isnull=False)
            .values_list("category_id")
            .annotate(n=Count("id"))
            .values_list("category_id", "n")
        )
        ids = {node.pk for node in nodes}
        children: dict[int | None, list[Category]] = {}
        for node in nodes:
            parent_id = node.parent_id if node.parent_id in ids else None
            if node.parent_id is not None and parent_id is None:
                continue  # otasi tanlovda yo'q — daraxtga kirmaydi
            children.setdefault(parent_id, []).append(node)

        def total(node, seen):
            seen.add(node.pk)
            node.own_part_count = counts.get(node.pk, 0)
            node.part_count = node.own_part_count + sum(
                total(child, seen) for child in children.get(node.pk, []) if child.pk not in seen
            )
            return node.part_count

        def build(node, depth, seen):
            seen.add(node.pk)
            node.depth = depth
            node.subcategories = []
            if max_depth is None or depth < max_depth:
                for child in children.get(node.pk, []):
                    if child.pk in seen or not (include_inactive or child.is_active):
                        continue
                    if only_with_parts and not child.part_count:
                        continue
                    node.subcategories.append(build(child, depth + 1, seen))
            return node

        roots = children.get(None, [])
        seen: set[int] = set()
        for root in roots:
            total(root, seen)
        seen = set()
        return [
            build(root, 1, seen) for root in roots
            if (include_inactive or root.is_active) and (root.part_count or not only_with_parts)
        ]


class Category(models.Model):
    parent = models.ForeignKey(
        "self", verbose_name=_("parent category"), on_delete=models.CASCADE, null=True, blank=True,
        related_name="children",
    )
    name = models.CharField(_("name"), max_length=150)
    slug = models.SlugField(
        _("slug"), max_length=160, unique=True,
        help_text=_("Latin letters, digits and hyphens. Used in links — do not change without need."),
    )
    icon = models.CharField(
        _("icon"), max_length=32, choices=CategoryIcon.choices, blank=True,
        help_text=_("For top-level groups. Subcategories inherit the icon of their group."),
    )
    keywords = models.TextField(
        _("search keywords"), blank=True,
        help_text=_("Synonyms, colloquial names and common misspellings, separated by commas "
                    "(e.g. balon, pokrishka, rezina). Used only in search, never shown as a title."),
    )
    description = models.TextField(_("description"), blank=True)
    is_active = models.BooleanField(
        _("active"), default=True, help_text=_("Inactive categories are hidden from customers."),
    )
    sort_order = models.PositiveSmallIntegerField(_("sort order"), default=0)
    level = models.PositiveSmallIntegerField(_("level"), default=0, editable=False)
    tree_path = models.CharField(max_length=255, blank=True, default="", editable=False, db_index=True)

    objects = CategoryQuerySet.as_manager()

    class Meta:
        ordering = ["tree_path", "sort_order", "name"]
        verbose_name = _("category")
        verbose_name_plural = _("categories")

    def __str__(self):
        return f"{self.parent} → {self.name}" if self.parent_id else self.name

    def clean(self):
        super().clean()
        if self.parent_id:
            if self.pk and self.parent_id == self.pk:
                raise ValidationError({"parent": _("A category cannot be its own parent.")})
            chain = [self.parent]
            node = self.parent
            seen = {self.pk}
            while node.parent_id:
                if node.parent_id in seen or node.pk in seen:
                    break
                seen.add(node.pk)
                node = node.parent
                chain.append(node)
            if self.pk and any(n.pk == self.pk for n in chain):
                raise ValidationError({"parent": _("A category cannot be placed inside its own subcategory.")})
            depth = len(chain) + 1 + (self._subtree_height() if self.pk else 0)
            if depth > CATEGORY_MAX_DEPTH:
                raise ValidationError(
                    {"parent": _("Categories can be at most %(depth)s levels deep.") % {"depth": CATEGORY_MAX_DEPTH}}
                )

    def _subtree_height(self) -> int:
        if not self.tree_path:
            return 0
        deepest = (
            Category.objects.filter(tree_path__startswith=self.tree_path)
            .order_by("-level").values_list("level", flat=True).first()
        )
        return (deepest or self.level) - self.level

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self._sync_tree_fields()

    def _sync_tree_fields(self, _depth: int = 0):
        """level va tree_path ni yangilaydi (o'zgarsa — bolalarni ham)."""
        segment = f"{self.sort_order:05d}{self.pk:09d}"
        if self.parent_id and _depth < 10:
            parent = Category.objects.only("tree_path", "level").get(pk=self.parent_id)
            path, level = parent.tree_path + segment, parent.level + 1
        else:
            path, level = segment, 0
        if path == self.tree_path and level == self.level:
            return
        Category.objects.filter(pk=self.pk).update(tree_path=path, level=level)
        self.tree_path, self.level = path, level
        for child in Category.objects.filter(parent_id=self.pk).exclude(pk=self.pk):
            child._sync_tree_fields(_depth + 1)

    # --- Shablonlar uchun ---------------------------------------------------------------------------

    def get_absolute_url(self):
        return f"{reverse('catalog:list')}?category={self.slug}"

    @property
    def icon_name(self) -> str:
        """Ikonka: o'ziniki, bo'lmasa eng yaqin ota guruhniki, bo'lmasa "package"."""
        node, guard = self, 0
        while node is not None and guard < 10:
            if node.icon:
                return node.icon
            node = node.parent if node.parent_id else None
            guard += 1
        return DEFAULT_CATEGORY_ICON

    def ancestors(self) -> list["Category"]:
        """Ota kategoriyalar: yuqori guruhdan to bevosita otagacha (o'zi kirmaydi)."""
        chain, node, seen = [], self, {self.pk}
        while node.parent_id and node.parent_id not in seen:
            node = node.parent
            seen.add(node.pk)
            chain.append(node)
        return chain[::-1]

    def breadcrumbs(self) -> list["Category"]:
        """Non-kroshkalar: ancestors() + o'zi."""
        return [*self.ancestors(), self]

    @property
    def root(self) -> "Category":
        chain = self.ancestors()
        return chain[0] if chain else self

    def descendant_ids(self, include_self: bool = True) -> set[int]:
        """O'zi va barcha ichki kategoriyalar id lari (katalog filtri uchun)."""
        if self.tree_path:
            ids = set(Category.objects.filter(tree_path__startswith=self.tree_path).values_list("pk", flat=True))
        else:  # tree_path hali yozilmagan (eski yozuv) — kenglik bo'yicha
            ids, frontier = {self.pk}, [self.pk]
            while frontier:
                frontier = list(Category.objects.filter(parent_id__in=frontier).exclude(pk__in=ids)
                                .values_list("pk", flat=True))
                ids.update(frontier)
        if not include_self:
            ids.discard(self.pk)
        return ids

    def keyword_list(self, lang: str | None = None) -> list[str]:
        value = getattr(self, f"keywords_{lang.replace('-', '_')}", "") if lang else self.keywords
        return [k.strip() for k in (value or "").split(",") if k.strip()]


class Part(models.Model):
    brand = models.ForeignKey(Brand, verbose_name=_("brand"), on_delete=models.PROTECT, related_name="parts")
    number = models.CharField(_("part number"), max_length=64)
    number_clean = models.CharField(_("cleaned number"), max_length=64, editable=False, db_index=True)
    name = models.CharField(_("name"), max_length=255)
    description = models.TextField(_("description"), blank=True)
    category = models.ForeignKey(
        Category, verbose_name=_("category"), on_delete=models.SET_NULL, null=True, blank=True, related_name="parts"
    )
    vehicle_type = models.ForeignKey(
        VehicleType, verbose_name=_("vehicle type"), on_delete=models.SET_NULL, null=True, blank=True,
        related_name="parts",
    )
    show_in_catalog = models.BooleanField(
        _("show in catalog"), default=False,
        help_text=_("Shown to customers as an example of parts we bring."),
    )
    in_stock = models.BooleanField(
        _("in stock"), default=False, db_index=True,
        help_text=_("Tick only if the part is in our warehouse right now. Not ticked — the part is brought to order."),
    )
    approx_price = models.BigIntegerField(
        _("approximate price, so'm"), null=True, blank=True,
        help_text=_("Shown as 'approximately'. Empty = 'price on request'."),
    )
    weight_kg = models.DecimalField(_("weight, kg"), max_digits=8, decimal_places=3, null=True, blank=True)
    created_at = models.DateTimeField(_("created"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated"), auto_now=True)

    class Meta:
        ordering = ["brand__name", "number_clean"]
        verbose_name = _("part")
        verbose_name_plural = _("parts")
        constraints = [models.UniqueConstraint(fields=["brand", "number_clean"], name="uniq_part_brand_number")]
        indexes = [GinIndex(fields=["number_clean"], name="part_number_trgm", opclasses=["gin_trgm_ops"])]

    def __str__(self):
        return f"{self.brand.name} {self.number} — {self.name}"

    def save(self, *args, **kwargs):
        self.number = self.number.strip()
        self.number_clean = clean_part_number(self.number)
        super().save(*args, **kwargs)

    @property
    def slug(self) -> str:
        return slugify(f"{self.brand.name}-{self.number_clean}") or "part"

    def get_absolute_url(self):
        return reverse("catalog:part", kwargs={"pk": self.pk, "slug": self.slug})

    def gallery(self) -> list["PartImage"]:
        """Rasmlar: asosiy rasm birinchi, keyin tartib bo'yicha (prefetch_related("images") bilan so'rovsiz)."""
        return sorted(self.images.all(), key=lambda im: (not im.is_primary, im.sort_order, im.pk or 0))

    @property
    def main_image(self) -> "PartImage | None":
        gallery = self.gallery()
        return gallery[0] if gallery else None

    def gallery_data(self) -> list[dict]:
        """JS galereya/lightbox uchun (json_script bilan): [{"alt", "thumb", "card", "large"}, ...]."""
        return [image.as_dict() for image in self.gallery()]

    @property
    def placeholder_icon(self) -> str:
        """Rasm yo'q bo'lsa ko'rsatiladigan ikonka — kategoriya (guruh) ikonkasi."""
        return self.category.icon_name if self.category_id else DEFAULT_CATEGORY_ICON

    def analogs(self):
        """Ikki tomonlama analoglar ro'yxati."""
        forward = Part.objects.filter(cross_as_analog__part=self)
        backward = Part.objects.filter(cross_as_part__analog=self)
        return (forward | backward).distinct().select_related("brand")


def part_image_path(instance, filename):
    """Yuklangan xom fayl vaqtincha shu yerga tushadi; ishlov berilgach master nomi `<id>-<xesh>.jpg` bo'ladi."""
    import uuid
    from pathlib import PurePath

    ext = PurePath(filename).suffix.lower()[:6] or ".jpg"
    return f"parts/{instance.part_id or 'new'}/upload-{uuid.uuid4().hex[:12]}{ext}"


PHOTO_HELP_TEXT = _(
    "JPEG, PNG or WebP, at least 400 px on the long side. Best: the whole part on a plain light background, "
    "no text or watermarks. Borders are trimmed automatically and the part is centred on a uniform background."
)


class Rendition(NamedTuple):
    """Rasmning bitta o'lchami: URL lar (WebP + JPEG) va o'lcham (width/height atributlari uchun)."""

    size: str
    width: int
    height: int
    webp: str
    jpg: str

    def as_dict(self) -> dict:
        return {"webp": self.webp, "jpg": self.jpg, "width": self.width, "height": self.height}


class PartImage(models.Model):
    part = models.ForeignKey(Part, verbose_name=_("part"), on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(
        _("photo"), upload_to=part_image_path, max_length=255,
        validators=[image_pipeline.validate_part_image], help_text=PHOTO_HELP_TEXT,
    )
    alt = models.CharField(
        _("photo description"), max_length=255, blank=True,
        help_text=_("Short description for screen readers and search engines. Empty = part name."),
    )
    is_primary = models.BooleanField(
        _("main photo"), default=False, help_text=_("Shown in the catalogue. Only one per part."),
    )
    sort_order = models.PositiveSmallIntegerField(_("sort order"), default=0)
    width = models.PositiveIntegerField(_("width, px"), null=True, blank=True, editable=False)
    height = models.PositiveIntegerField(_("height, px"), null=True, blank=True, editable=False)
    content_hash = models.CharField(max_length=16, blank=True, default="", editable=False)
    renditions = models.JSONField(default=dict, blank=True, editable=False)

    class Meta:
        ordering = ["-is_primary", "sort_order", "id"]
        verbose_name = _("part image")
        verbose_name_plural = _("part images")
        constraints = [
            models.UniqueConstraint(
                fields=["part"], condition=Q(is_primary=True), name="uniq_part_primary_image"
            ),
        ]

    def __str__(self):
        return self.image.name

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        # Bazadagi fayl nomi — rasm almashtirilganda eski master faylini o'chirish uchun
        instance._stored_image_name = dict(zip(field_names, values)).get("image") or ""
        return instance

    def save(self, *args, **kwargs):
        new_upload = bool(self.image) and not getattr(self.image, "_committed", True)
        with transaction.atomic():
            others = PartImage.objects.filter(part_id=self.part_id).exclude(pk=self.pk)
            if self.is_primary:
                others.filter(is_primary=True).update(is_primary=False)
            elif not others.filter(is_primary=True).exists():
                self.is_primary = True  # qismning birinchi (yagona) rasmi — asosiy
            super().save(*args, **kwargs)
        previous = getattr(self, "_stored_image_name", "")
        if new_upload or (self.image and not self.renditions):
            replaced = {previous} if new_upload and previous and previous != self.image.name else set()
            self.build_renditions(reencode_master=new_upload or not self.content_hash, replaced=replaced)
        self._stored_image_name = self.image.name if self.image else ""

    def build_renditions(self, *, reencode_master: bool = False, replaced: set[str] | None = None) -> bool:
        """Master va o'lchamlarni yasaydi, bazaga yozadi, eski fayllarni (commit dan keyin) o'chiradi.
        `replaced` — almashtirilgan eski master fayl(lar)i."""
        try:
            result = image_pipeline.process(self, reencode_master=reencode_master)
        except Exception:  # noqa: BLE001 — rasm saqlansin, sahifa asl fayl bilan ishlayveradi
            logger.exception("Qism rasmiga ishlov berib bo'lmadi: PartImage #%s", self.pk)
            if reencode_master:
                # Yangi fayl saqlandi, lekin o'lchamlar yasalmadi — eski o'lchamlar endi boshqa rasmga tegishli
                names = (image_pipeline.rendition_files(self.renditions) | set(replaced or ())) - {self.image.name}
                self.renditions, self.content_hash = {}, ""
                PartImage.objects.filter(pk=self.pk).update(renditions={}, content_hash="")
                storage = self.image.storage
                transaction.on_commit(lambda: image_pipeline.delete_files(storage, names))
            return False
        result.obsolete |= set(replaced or ()) - {result.image_name}
        self.image.name = result.image_name
        self.width, self.height = result.width, result.height
        self.content_hash, self.renditions = result.content_hash, result.renditions
        PartImage.objects.filter(pk=self.pk).update(
            image=result.image_name, width=result.width, height=result.height,
            content_hash=result.content_hash, renditions=result.renditions,
        )
        if result.obsolete:
            storage, names = self.image.storage, set(result.obsolete)
            transaction.on_commit(lambda: image_pipeline.delete_files(storage, names))
        return True

    def stored_files(self) -> set[str]:
        return image_pipeline.rendition_files(self.renditions) | ({self.image.name} if self.image else set())

    # --- Shablonlar uchun ---------------------------------------------------------------------------

    @property
    def alt_text(self) -> str:
        return self.alt or (self.part.name if self.part_id else "")

    def rendition(self, size: str = "card") -> Rendition:
        if size not in image_pipeline.RENDITIONS:
            raise ValueError(f"Noma'lum o'lcham: {size!r}")
        width, height = image_pipeline.RENDITIONS[size]
        entry = (self.renditions or {}).get(size) or {}
        storage = self.image.storage
        if entry.get("jpg"):
            return Rendition(size, entry.get("w", width), entry.get("h", height),
                             storage.url(entry["webp"]) if entry.get("webp") else "", storage.url(entry["jpg"]))
        # Ishlov berilmagan (eski yoki xato) — asl fayl, CSS object-fit: contain bilan
        return Rendition(size, width, height, "", self.image.url if self.image else "")

    @property
    def thumb(self) -> Rendition:
        return self.rendition("thumb")

    @property
    def card(self) -> Rendition:
        return self.rendition("card")

    @property
    def large(self) -> Rendition:
        return self.rendition("large")

    @property
    def is_processed(self) -> bool:
        return bool((self.renditions or {}).get("card", {}).get("jpg"))

    def as_dict(self) -> dict:
        return {"alt": self.alt_text, **{size: self.rendition(size).as_dict() for size in ("thumb", "card", "large")}}


class PartCross(models.Model):
    """Analoglar (kross). Ikki tomonlama ishlatiladi."""

    class Source(models.TextChoices):
        MANUAL = "manual", _("Entered by manager")
        ORDER = "order", _("From an order")
        CATALOG = "catalog", _("From a catalogue")

    class Confidence(models.TextChoices):
        VERIFIED = "verified", _("Verified")
        PROBABLE = "probable", _("Probable")

    part = models.ForeignKey(Part, verbose_name=_("part"), on_delete=models.CASCADE, related_name="cross_as_part")
    analog = models.ForeignKey(
        Part, verbose_name=_("analog"), on_delete=models.CASCADE, related_name="cross_as_analog"
    )
    source = models.CharField(_("source"), max_length=16, choices=Source.choices, default=Source.MANUAL)
    confidence = models.CharField(
        _("confidence"), max_length=16, choices=Confidence.choices, default=Confidence.PROBABLE
    )

    class Meta:
        verbose_name = _("analog")
        verbose_name_plural = _("analogs")
        constraints = [
            models.UniqueConstraint(fields=["part", "analog"], name="uniq_part_cross"),
            models.CheckConstraint(condition=~models.Q(part=models.F("analog")), name="part_cross_not_self"),
        ]

    def __str__(self):
        return f"{self.part.number} ↔ {self.analog.number}"


class PartFitment(models.Model):
    """Moslik: qism qaysi avtomobilga to'g'ri kelgani tasdiqlangan."""

    part = models.ForeignKey(Part, verbose_name=_("part"), on_delete=models.CASCADE, related_name="fitments")
    make = models.ForeignKey(Make, verbose_name=_("make"), on_delete=models.CASCADE, related_name="fitments")
    model = models.ForeignKey(
        VehicleModel, verbose_name=_("model"), on_delete=models.CASCADE, null=True, blank=True,
        related_name="fitments", help_text=_("Empty = fits all models of the make."),
    )
    modification = models.ForeignKey(
        Modification, verbose_name=_("modification"), on_delete=models.CASCADE, null=True, blank=True,
        related_name="fitments",
    )
    year_from = models.PositiveSmallIntegerField(_("year from"), null=True, blank=True)
    year_to = models.PositiveSmallIntegerField(_("year to"), null=True, blank=True)
    vin = models.CharField(_("VIN"), max_length=20, blank=True, help_text=_("VIN of the car it was confirmed on."))
    note = models.CharField(_("note"), max_length=255, blank=True)

    class Meta:
        verbose_name = _("fitment")
        verbose_name_plural = _("fitments")

    def __str__(self):
        target = self.modification or self.model or self.make
        return f"{self.part.number} → {target}"

    def save(self, *args, **kwargs):
        if self.modification_id and not self.model_id:
            self.model_id = self.modification.model_id
        if self.model_id and not self.make_id:
            self.make_id = self.model.make_id
        super().save(*args, **kwargs)
