"""Qism rasmlarining o'lchamlarini (thumb/card/medium/large, WebP + JPEG) qayta yasaydi.

    python manage.py rebuild_part_images              # barchasi
    python manage.py rebuild_part_images --missing    # faqat o'lchami yo'q yoki eski ko'rinishdagilar (masalan, logosiz)
    python manage.py rebuild_part_images --part 15    # bitta qism rasmlari
    python manage.py rebuild_part_images --reencode   # master (asl nusxa) ham qayta yoziladi: EXIF/GPS tozalanadi

Ishlov berilmagan (eski) rasmlarda master har doim qayta yoziladi — metama'lumot olib tashlanadi.
"""

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q

from apps.catalog.images import PIPELINE_VERSION, RENDITIONS
from apps.catalog.models import PartImage


class Command(BaseCommand):
    help = "Qism rasmlarini bir xil o'lchamlarga qayta ishlaydi (eski fayllar o'chiriladi)."

    def add_arguments(self, parser):
        parser.add_argument("--missing", action="store_true", help="faqat o'lchamlari yo'q yoki eskirgan rasmlar")
        parser.add_argument("--part", type=int, action="append", help="faqat shu qism (id), bir necha marta")
        parser.add_argument("--reencode", action="store_true", help="master faylni ham qayta yozish")

    def handle(self, *args, **options):
        qs = PartImage.objects.select_related("part").order_by("part_id", "id")
        if options["part"]:
            qs = qs.filter(part_id__in=options["part"])
        if options["missing"]:
            lacking = Q(content_hash="")
            for size in RENDITIONS:
                lacking |= ~Q(renditions__has_key=size)
            # Ishlov qoidasi o'zgargan (fayl nomidagi versiya eski) — qayta yasaladi
            lacking |= ~Q(renditions__card__jpg__contains=f"-v{PIPELINE_VERSION}-")
            qs = qs.filter(lacking)
        ok = failed = 0
        for image in qs.iterator(chunk_size=100):
            if not image.image:
                continue
            with transaction.atomic():
                done = image.build_renditions(reencode_master=options["reencode"] or not image.content_hash)
            if done:
                ok += 1
            else:
                failed += 1
                self.stderr.write(f"Xato: PartImage #{image.pk} ({image.image.name})")
        self.stdout.write(self.style.SUCCESS(f"Rasmlar qayta ishlandi: {ok}, xato: {failed}"))
