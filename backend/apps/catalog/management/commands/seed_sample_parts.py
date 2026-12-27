"""Katalogga 10 ta namunaviy qism qo'shadi (nom va tavsif 4 tilda, kategoriya, moslik, logoli rasm).

    python manage.py seed_sample_parts

Qayta ishga tushirish xavfsiz: bazada bor qismga tegilmaydi. Avval `seed_reference` va `seed_categories` bajarilsin.
"""

from django.core.management.base import BaseCommand, CommandError

from apps.catalog.models import Category
from apps.catalog.sample_parts import seed_sample_parts


class Command(BaseCommand):
    help = "Katalogga 10 ta namunaviy ehtiyot qism qo'shadi."

    def handle(self, *args, **options):
        if not Category.objects.exists():
            raise CommandError("Avval kategoriyalarni qo'shing: python manage.py seed_categories")
        created, existing = seed_sample_parts()
        self.stdout.write(self.style.SUCCESS(f"Namunaviy qismlar: +{created} yangi, {existing} tasi oldindan bor."))
