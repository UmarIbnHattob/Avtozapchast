from modeltranslation.translator import TranslationOptions, register

from .models import AppRelease


@register(AppRelease)
class AppReleaseTranslation(TranslationOptions):
    fields = ("notes",)
