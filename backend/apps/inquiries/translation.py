from modeltranslation.translator import TranslationOptions, register

from .models import ReplyTemplate


@register(ReplyTemplate)
class ReplyTemplateTranslation(TranslationOptions):
    fields = ("title", "text")
