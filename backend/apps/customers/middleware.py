"""Sessiyadagi mijozni `request.customer` ga biriktiradi."""

from django.utils.functional import SimpleLazyObject

SESSION_KEY = "customer_id"


def _get_customer(request):
    from .models import Customer

    customer_id = request.session.get(SESSION_KEY)
    if not customer_id:
        return None
    return Customer.objects.filter(pk=customer_id).first()


class CustomerMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.customer = SimpleLazyObject(lambda: _get_customer(request))
        return self.get_response(request)


def login_customer(request, customer):
    from django.utils import timezone

    request.session.cycle_key()
    request.session[SESSION_KEY] = customer.pk
    customer.last_login_at = timezone.now()
    customer.save(update_fields=["last_login_at"])
    request.customer = customer


def logout_customer(request):
    request.session.pop(SESSION_KEY, None)
    request.session.cycle_key()
    request.customer = None
