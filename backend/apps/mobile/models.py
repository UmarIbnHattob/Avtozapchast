"""Saytdan yuklab olinadigan Android ilovalar (APK) — ilova do'konlarisiz tarqatish.

Ega yoki admin imzolangan `app-release.apk` ni admin panelda yuklaydi va e'lon qiladi; mijozlar `/ilova/` sahifasidan,
menejerlar menejer panelidan ("Yana" → "Menejer ilovasi (APK)") oxirgi e'lon qilingan versiyani yuklab oladi.

Qoidalar:
- fayl haqiqatan APK bo'lishi kerak: `.apk` kengaytmasi, ZIP sarlavhasi (`PK\\x03\\x04`), ichida `AndroidManifest.xml`;
- hajmi `settings.MOBILE_APK_MAX_MB` dan oshmaydi;
- `version_code` har ilova uchun yagona va oxirgi e'lon qilingan versiyadan katta bo'lishi shart — Android kichik
  versionCode li APK ni kattasining ustiga o'rnatmaydi (mijoz yangilay olmay qoladi);
- SHA-256 va hajm fayldan avtomatik hisoblanadi; yuklangan fayl keyin almashtirilmaydi (yangi versiya — yangi yozuv).
"""

import hashlib
import zipfile

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import F
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from .storage import PRIVATE_PREFIX, PUBLIC_PREFIX, release_storage

APK_CONTENT_TYPE = "application/vnd.android.package-archive"
ZIP_MAGIC = b"PK\x03\x04"
MANIFEST_NAME = "AndroidManifest.xml"
CACHE_KEY = "mobile:published-release:{app}"
CACHE_TTL = 60 * 60

version_name_validator = RegexValidator(
    r"^\d{1,4}(\.\d{1,4}){0,3}(-[0-9A-Za-z]+(\.[0-9A-Za-z]+)*)?$",
    _("Use digits and dots, for example 1.2.0 (optionally with a suffix: 1.2.0-beta.1)."),
)


def _is_new_upload(file) -> bool:
    """Yangi tanlangan (hali saqlanmagan) fayl. Saqlangan fayl qayta tekshirilmaydi va qayta hisoblanmaydi."""
    return bool(file) and not getattr(file, "_committed", True)


def file_digest(file) -> tuple[str, int]:
    """(SHA-256 hex, hajm baytda) — fayl bo'laklab o'qiladi (150 MB xotiraga olinmaydi)."""
    digest = hashlib.sha256()
    size = 0
    for chunk in file.chunks():
        digest.update(chunk)
        size += len(chunk)
    file.seek(0)
    return digest.hexdigest(), size


def validate_apk(file):
    """APK fayl tekshiruvi: hajm, ZIP sarlavhasi va AndroidManifest.xml."""
    if not _is_new_upload(file):
        return
    limit_mb = settings.MOBILE_APK_MAX_MB
    if (getattr(file, "size", 0) or 0) > limit_mb * 1024 * 1024:
        raise ValidationError(
            _("The file is too large. Maximum %(mb)s MB.") % {"mb": limit_mb}, code="apk_too_large"
        )
    file.seek(0)
    head = file.read(4)
    file.seek(0)
    if head != ZIP_MAGIC:
        raise ValidationError(_("This is not an APK file (Android app package)."), code="apk_not_zip")
    try:
        with zipfile.ZipFile(file) as archive:
            has_manifest = MANIFEST_NAME in archive.namelist()
    except (zipfile.BadZipFile, OSError, ValueError):
        has_manifest = False
    finally:
        file.seek(0)
    if not has_manifest:
        raise ValidationError(
            _("The file has no AndroidManifest.xml — it is not an Android app package."), code="apk_no_manifest"
        )


def release_upload_to(instance, filename):
    """Fayl nomi tarkibiy xeshdan: `apps/autozapchast-1.2.0-<sha256[:16]>.apk` (mijoz, ochiq media) yoki
    `manager-apps/az-menejer-1.2.0-<...>.apk` (menejer, yopiq joy). Asl nom saqlanmaydi."""
    digest = instance.sha256 or file_digest(instance.apk)[0]
    if instance.app == AppRelease.App.MANAGER:
        return f"{PRIVATE_PREFIX}az-menejer-{instance.version_name}-{digest[:16]}.apk"
    return f"{PUBLIC_PREFIX}autozapchast-{instance.version_name}-{digest[:16]}.apk"


class AppReleaseQuerySet(models.QuerySet):
    def published(self):
        return self.filter(is_published=True)

    def latest_for(self, app):
        return self.published().filter(app=app).order_by("-version_code").first()


class AppRelease(models.Model):
    class App(models.TextChoices):
        CUSTOMER = "customer", _("Customer app")
        MANAGER = "manager", _("Manager app")

    app = models.CharField(_("app"), max_length=16, choices=App.choices, default=App.CUSTOMER)
    version_name = models.CharField(
        _("version name"), max_length=32, validators=[version_name_validator],
        help_text=_("Shown to users, for example 1.2.0."),
    )
    version_code = models.PositiveIntegerField(
        _("version code"), validators=[MinValueValidator(1)],
        help_text=_(
            "The versionCode the APK was built with (the build number of the GitHub workflow run). "
            "It must be greater than the published version, otherwise phones will not install the update."
        ),
    )
    apk = models.FileField(
        _("APK file"), storage=release_storage, upload_to=release_upload_to, max_length=255,
        validators=[FileExtensionValidator(["apk"]), validate_apk],
        help_text=_("The signed app-release.apk. Large files take a while to upload — do not close the page."),
    )
    sha256 = models.CharField(_("SHA-256"), max_length=64, editable=False, blank=True)
    size = models.PositiveBigIntegerField(_("size (bytes)"), default=0, editable=False)
    notes = models.TextField(_("what's new"), blank=True, help_text=_("Optional, shown on the download page."))
    is_published = models.BooleanField(
        _("published"), default=False, help_text=_("The latest published version is offered for download."),
    )
    download_count = models.PositiveIntegerField(_("downloads"), default=0, editable=False)
    created_at = models.DateTimeField(_("created"), auto_now_add=True)
    published_at = models.DateTimeField(_("published at"), null=True, blank=True, editable=False)

    objects = AppReleaseQuerySet.as_manager()

    class Meta:
        verbose_name = _("app release")
        verbose_name_plural = _("app releases")
        ordering = ["app", "-version_code"]
        constraints = [
            models.UniqueConstraint(
                fields=["app", "version_code"], name="mobile_apprelease_unique_version_code",
                violation_error_message=_("This app already has a release with this version code."),
            ),
        ]

    def __str__(self):
        return f"{self.get_app_display()} {self.version_name} ({self.version_code})"

    # --- Tekshiruv ---

    def _was_published(self) -> bool:
        if self._state.adding or not self.pk:
            return False
        return AppRelease.objects.filter(pk=self.pk, is_published=True).exists()

    def clean(self):
        super().clean()
        errors = {}
        if _is_new_upload(self.apk):
            try:
                self.sha256, self.size = file_digest(self.apk)
            except (OSError, ValueError):
                errors["apk"] = gettext("The file could not be read. Upload it again.")
            else:
                duplicate = AppRelease.objects.filter(app=self.app, sha256=self.sha256).exclude(pk=self.pk).first()
                if duplicate:
                    errors["apk"] = gettext("This APK file has already been uploaded as version %(version)s.") % {
                        "version": duplicate.version_name
                    }
        # Yangi yozuv yoki e'lon qilinayotgan versiya oxirgi e'lon qilingandan katta bo'lishi kerak
        if self.version_code and (self._state.adding or (self.is_published and not self._was_published())):
            latest = (
                AppRelease.objects.published().filter(app=self.app).exclude(pk=self.pk)
                .order_by("-version_code").first()
            )
            if latest and self.version_code <= latest.version_code:
                errors["version_code"] = gettext(
                    "The version code must be greater than %(code)s — the code of the published version %(version)s. "
                    "Android does not install an older build over a newer one."
                ) % {"code": latest.version_code, "version": latest.version_name}
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if _is_new_upload(self.apk):
            self.sha256, self.size = file_digest(self.apk)
        if self.is_published and not self.published_at:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)
        cache.delete(CACHE_KEY.format(app=self.app))

    def delete(self, *args, **kwargs):
        file = self.apk
        result = super().delete(*args, **kwargs)
        cache.delete(CACHE_KEY.format(app=self.app))
        if file and file.name:
            try:
                file.storage.delete(file.name)
            except OSError:
                pass
        return result

    # --- Ko'rsatish ---

    @property
    def is_private(self) -> bool:
        return self.app == self.App.MANAGER

    @property
    def download_filename(self) -> str:
        prefix = "az-menejer" if self.is_private else "autozapchast"
        return f"{prefix}-{self.version_name}.apk"

    @property
    def size_mb(self) -> str:
        """"12.3" — sahifada "12.3 MB" (bitta kasr, tilga bog'liq bo'lmagan nuqta)."""
        return f"{self.size / (1024 * 1024):.1f}"

    def count_download(self):
        AppRelease.objects.filter(pk=self.pk).update(download_count=F("download_count") + 1)


def published_release_exists(app=AppRelease.App.CUSTOMER) -> bool:
    """Shablonlar uchun (footer, o'rnatish banneri): e'lon qilingan versiya bormi — keshlanadi, saqlashda tozalanadi."""
    key = CACHE_KEY.format(app=app)
    value = cache.get(key)
    if value is None:
        value = AppRelease.objects.published().filter(app=app).exists()
        cache.set(key, value, CACHE_TTL)
    return value
