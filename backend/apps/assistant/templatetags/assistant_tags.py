from django import template

from ..services import ai_status

register = template.Library()


@register.inclusion_tag("manager/partials/assistant_status.html", takes_context=True)
def ai_status_card(context):
    """Sozlamalar sahifasida AI holati (faqat ega va adminlar ko'radi)."""
    request = context.get("request")
    user = getattr(request, "user", None)
    show = bool(user and getattr(user, "is_admin_role", False))
    return {"show": show, "ai": ai_status() if show else None, "request": request}
