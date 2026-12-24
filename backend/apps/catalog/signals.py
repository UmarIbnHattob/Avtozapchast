"""Katalog signallari: rasm fayllarini tozalash, asosiy rasmni saqlash, qidiruv indeksi va sahifa keshini yangilash."""

from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from . import images as image_pipeline
from .models import Category, Part, PartImage


@receiver(post_delete, sender=PartImage)
def part_image_deleted(sender, instance: PartImage, **kwargs):
    """Fayllar (master + barcha o'lchamlar) commit dan keyin o'chiriladi; asosiy rasm o'chsa — keyingisi asosiy."""
    storage, names = instance.image.storage, instance.stored_files()
    if names:
        transaction.on_commit(lambda: image_pipeline.delete_files(storage, names))
    if instance.is_primary:
        successor = (
            PartImage.objects.filter(part_id=instance.part_id).order_by("sort_order", "id").first()
        )
        if successor is not None:
            PartImage.objects.filter(pk=successor.pk).update(is_primary=True)


@receiver(post_save, sender=Category)
@receiver(post_delete, sender=Category)
def category_changed(sender, **kwargs):
    from .services import clear_category_search_index

    clear_category_search_index()


@receiver(post_save, sender=Category)
@receiver(post_delete, sender=Category)
@receiver(post_save, sender=Part)
@receiver(post_delete, sender=Part)
def catalog_changed(sender, **kwargs):
    """Kategoriyalar daraxti sahifalarda keshlangan — yangi versiya darhol ko'rinsin.
    Commit dan keyin yana bir marta: orada ochilgan sahifa eski ma'lumotni yangi versiya bilan keshlab qo'ymasin."""
    from .services import bump_catalog_version

    bump_catalog_version()
    transaction.on_commit(bump_catalog_version)
