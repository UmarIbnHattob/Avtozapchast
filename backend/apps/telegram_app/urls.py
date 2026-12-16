from django.urls import path

from . import views

app_name = "tgapp"
urlpatterns = [
    path("", views.entry, name="entry"),
    path("auth/", views.auth, name="auth"),
    path("consent/", views.consent, name="consent"),
    path("status/", views.status, name="status"),
]
