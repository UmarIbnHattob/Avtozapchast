from modeltranslation.translator import TranslationOptions, register

from .models import Category, Part, PartImage


@register(Category)
class CategoryTranslation(TranslationOptions):
    fields = ("name", "keywords", "description")


@register(Part)
class PartTranslation(TranslationOptions):
    fields = ("name", "description")


@register(PartImage)
class PartImageTranslation(TranslationOptions):
    fields = ("alt",)
