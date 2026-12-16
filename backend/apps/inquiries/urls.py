from django.urls import path

from . import views

app_name = "inquiries"
urlpatterns = [
    path("", views.create, name="create"),
    path("<str:token>/", views.public, name="public"),
]
