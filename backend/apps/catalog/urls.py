from django.urls import path

from . import views

app_name = "catalog"
urlpatterns = [
    path("", views.part_list, name="list"),
    path("qidiruv/", views.search, name="search"),
    path("qism/<int:pk>-<slug:slug>/", views.part_detail, name="part"),
]
