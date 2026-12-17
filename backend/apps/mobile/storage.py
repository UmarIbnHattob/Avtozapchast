"""Android ilova fayllari (APK) uchun saqlash joyi.

Bitta `AppRelease.apk` maydoni, lekin ikki xil joy:
- mijoz ilovasi — ochiq media (`apps/...`): hamma yuklab oladi, Caddy ham to'g'ridan-to'g'ri bera oladi;
- menejer ilovasi — yopiq saqlash joyi (`manager-apps/...`, `private_storage`): faqat kirgan xodimga Django orqali.

Qaysi joy — fayl nomining boshidan aniqlanadi (`upload_to` uni ilova turiga qarab beradi). Backend har chaqiruvda
`storages` dan olinadi — testlarda `settings.STORAGES` / `MEDIA_ROOT` almashtirilsa ham to'g'ri joyga yoziladi.
"""

from django.core.files.storage import Storage, storages
from django.utils.deconstruct import deconstructible

PUBLIC_PREFIX = "apps/"
PRIVATE_PREFIX = "manager-apps/"


def is_private_name(name: str) -> bool:
    return (name or "").replace("\\", "/").startswith(PRIVATE_PREFIX)


@deconstructible(path="apps.mobile.storage.ReleaseStorage")
class ReleaseStorage(Storage):
    def backend(self, name: str) -> Storage:
        return storages["private"] if is_private_name(name) else storages["default"]

    def _open(self, name, mode="rb"):
        return self.backend(name).open(name, mode)

    def save(self, name, content, max_length=None):
        return self.backend(name).save(name, content, max_length=max_length)

    def _save(self, name, content):  # pragma: no cover — save() to'g'ridan-to'g'ri backendga beradi
        return self.backend(name).save(name, content)

    def get_available_name(self, name, max_length=None):
        return self.backend(name).get_available_name(name, max_length=max_length)

    def delete(self, name):
        return self.backend(name).delete(name)

    def exists(self, name):
        return self.backend(name).exists(name)

    def size(self, name):
        return self.backend(name).size(name)

    def path(self, name):
        return self.backend(name).path(name)

    def url(self, name):
        if is_private_name(name):
            # Yopiq fayl — ochiq manzili yo'q (menejer panelidagi ko'rinish orqali beriladi)
            raise ValueError("This file is not accessible via a URL.")
        return self.backend(name).url(name)

    def listdir(self, path):
        return self.backend(path).listdir(path)

    def get_modified_time(self, name):
        return self.backend(name).get_modified_time(name)


def release_storage():
    return ReleaseStorage()
