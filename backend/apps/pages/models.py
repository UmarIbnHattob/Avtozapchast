"""Tahrirlanadigan matnli sahifalar (oferta, maxfiylik siyosati). Adminlar 4 tilda yozadi."""

from django.db import models
from django.urls import reverse
from django.utils.translation import gettext_lazy as _


class Page(models.Model):
    slug = models.SlugField(_("slug"), max_length=64, unique=True)
    title = models.CharField(_("title"), max_length=200)
    body = models.TextField(_("text"), help_text=_("Plain text. Empty lines separate paragraphs; lines starting with ## are headings."))
    is_published = models.BooleanField(_("published"), default=True)
    is_draft_notice = models.BooleanField(
        _("show 'draft, being reviewed by a lawyer' notice"), default=True
    )
    updated_at = models.DateTimeField(_("updated"), auto_now=True)

    class Meta:
        ordering = ["slug"]
        verbose_name = _("page")
        verbose_name_plural = _("pages")

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("pages:page", kwargs={"slug": self.slug})

    def blocks(self):
        """Matnni sarlavha va paragraflarga ajratadi (HTML yozish shart emas, xavfsiz)."""
        result = []
        for chunk in (self.body or "").replace("\r\n", "\n").split("\n\n"):
            chunk = chunk.strip()
            if not chunk:
                continue
            if chunk.startswith("## "):
                result.append({"type": "h", "text": chunk[3:].strip()})
            elif all(line.strip().startswith("- ") for line in chunk.splitlines()):
                result.append({"type": "ul", "items": [line.strip()[2:] for line in chunk.splitlines()]})
            else:
                result.append({"type": "p", "text": chunk})
        return result
