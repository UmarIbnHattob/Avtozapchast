from django.urls import path

from . import views

app_name = "customers"
urlpatterns = [
    path("kirish/", views.login, name="login"),
    path("kirish/telegram/<str:token>/", views.telegram_poll, name="telegram_poll"),
    path("kirish/telegram/<str:token>/kod/", views.telegram_verify, name="telegram_verify"),
    path("kirish/kod/", views.send_code, name="send_code"),
    path("kirish/tasdiqlash/", views.verify_code, name="verify_code"),
    path("kirish/boshqa-raqam/", views.change_phone, name="change_phone"),
    path("chiqish/", views.logout, name="logout"),
    path("kabinet/", views.cabinet, name="cabinet"),
    path("garaj/", views.garage, name="garage"),
    path("garaj/sinxron/", views.garage_sync, name="garage_sync"),
    path("garaj/modellar/", views.models_options, name="models_options"),
    path("garaj/markalar/", views.makes_options, name="makes_options"),
]
