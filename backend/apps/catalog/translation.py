from modeltranslation.translator import TranslationOptions, register

from .models import Category, Part


@register(Category)
class CategoryTranslation(TranslationOptions):
    fields = ("name",)


@register(Part)
class PartTranslation(TranslationOptions):
    fields = ("name", "description")
