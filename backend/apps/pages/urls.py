from django.urls import path

from . import views

app_name = "pages"
urlpatterns = [
    path("", views.home, name="home"),
    path("yetkazish/", views.delivery, name="delivery"),
    path("tolov/", views.payment, name="payment"),
    path("qaytarish/", views.returns, name="returns"),
    path("aloqa/", views.contacts, name="contacts"),
    path("sahifa/<slug:slug>/", views.page, name="page"),
]
