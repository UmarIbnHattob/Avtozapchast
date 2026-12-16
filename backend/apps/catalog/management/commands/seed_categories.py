"""Qismlar kategoriyalari daraxtini (apps/catalog/category_tree.py) bazaga yozadi.

    python manage.py seed_categories               # yaratadi va nomlar/kalit so'zlarni yangilaydi (slug bo'yicha)
    python manage.py seed_categories --keep-edits  # admin o'zgartirgan nomlar, joylashuv va tartibga tegmaydi
    python manage.py seed_categories --prune       # daraxtda yo'q va qismi yo'q kategoriyalarni faolsizlantiradi

Qayta ishga tushirish xavfsiz. Hech narsa o'chirilmaydi; kategoriyasi bor qismlar o'z joyida qoladi.
"""

from django.core.management.base import BaseCommand

from apps.catalog.models import Category
from apps.catalog.seeding import seed_category_tree


class Command(BaseCommand):
    help = "Qismlar kategoriyalari daraxtini (4 tilda, kalit so'zlar bilan) qo'shadi va yangilaydi."

    def add_arguments(self, parser):
        parser.add_argument("--keep-edits", action="store_true",
                            help="admin tahrirlagan nomlar, ota kategoriya, tartib va ikonkani o'zgartirmaslik")
        parser.add_argument("--prune", action="store_true",
                            help="daraxtda yo'q va qismi yo'q kategoriyalarni faolsizlantirish (o'chirmaydi)")

    def handle(self, *args, **options):
        stats = seed_category_tree(keep_edits=options["keep_edits"], prune=options["prune"])
        total = Category.objects.count()
        active = Category.objects.filter(is_active=True).count()
        self.stdout.write(self.style.SUCCESS(f"Kategoriyalar: {stats} (jami {total}, faol {active})"))
