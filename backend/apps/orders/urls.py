from django.urls import path

from . import views

app_name = "orders"
urlpatterns = [
    path("", views.lookup, name="lookup"),
    path("<str:token>/", views.public, name="public"),
    path("<str:token>/qaytarish/", views.return_request, name="return"),
    path("<str:token>/summa/", views.advance_amount, name="advance_amount"),
    path("<str:token>/tolov/", views.payment_claim, name="payment_claim"),
]
