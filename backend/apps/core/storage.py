"""Statik fayllar ombori: xeshlangan nom + CSS/JS siqish (izoh va bo'shliqlarsiz) + gzip/brotli nusxalar.

collectstatic paytida ishlaydi; manba fayllar (backend/static) o'zgarmaydi — izohlar kodda qoladi, mijozga yuborilmaydi.
"""

import rcssmin
import rjsmin
from django.core.files.base import ContentFile
from whitenoise.storage import CompressedManifestStaticFilesStorage

# Faqat o'zimizning fayllar: uchinchi tomon (admin) va tayyor siqilganlariga (*.min.js) tegilmaydi
OWN_PREFIXES = ("css/", "js/", "fonts/")


def minify(name: str, text: str) -> str:
    if name.endswith(".css"):
        return rcssmin.cssmin(text)
    return rjsmin.jsmin(text)


def should_minify(name: str) -> bool:
    name = name.replace("\\", "/")
    return name.startswith(OWN_PREFIXES) and name.endswith((".css", ".js")) and ".min." not in name


class _MinifiedSource:
    """Manba omborni o'raydi: `open()` siqilgan mazmunni qaytaradi (xesh ham shu mazmundan hisoblanadi)."""

    def __init__(self, storage):
        self._storage = storage

    def __getattr__(self, attr):
        return getattr(self._storage, attr)

    def open(self, name, mode="rb"):
        with self._storage.open(name, mode) as fh:
            return ContentFile(minify(name, fh.read().decode("utf-8")).encode("utf-8"), name=name)


class MinifiedManifestStaticFilesStorage(CompressedManifestStaticFilesStorage):
    def post_process(self, paths, dry_run=False, **options):
        paths = {
            name: (_MinifiedSource(source), path) if should_minify(name) else (source, path)
            for name, (source, path) in paths.items()
        }
        yield from super().post_process(paths, dry_run=dry_run, **options)
