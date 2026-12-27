from django.urls import path

from apps.mobile import views as mobile_views

from . import assistant_views, payment_views, staff_views, views

app_name = "manager"
urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("kirish/", views.login_view, name="login"),
    path("chiqish/", views.logout_view, name="logout"),
    path("menyu/", views.more, name="more"),
    # Menejer Android ilovasi (APK, yopiq joydan — faqat xodimlarga)
    path("ilova/", mobile_views.manager_app_page, name="app"),
    path("ilova/yuklab-olish/", mobile_views.manager_app_download, name="app_download"),
    # So'rovlar
    path("sorovlar/", views.inquiry_list, name="inquiry_list"),
    path("sorovlar/yangi/", views.inquiry_add, name="inquiry_add"),
    path("sorovlar/<int:pk>/", views.inquiry_detail, name="inquiry"),
    path("sorovlar/<int:pk>/holat/", views.inquiry_status, name="inquiry_status"),
    path("sorovlar/<int:pk>/menga/", views.inquiry_assign, name="inquiry_assign"),
    path("sorovlar/<int:pk>/izoh/", views.inquiry_note, name="inquiry_note"),
    path("sorovlar/<int:pk>/yuborish/", views.inquiry_send, name="inquiry_send"),
    path("qism/<int:item_pk>/variant/", views.quote_add, name="quote_add"),
    path("qism/<int:pk>/soni/", views.item_quantity, name="item_quantity"),
    path("qism/<int:item_pk>/narx/", views.price_preview, name="price_preview"),
    path("variant/<int:pk>/", views.quote_edit, name="quote_edit"),
    # AI yordamchi: yetkazib beruvchi xabarini ajratish va katalogdan taklif (hech narsa saqlanmaydi)
    path("qism/<int:item_pk>/yordamchi/", assistant_views.assistant_parse, name="assistant_parse"),
    path("qism/<int:item_pk>/katalogdan/", assistant_views.assistant_catalog, name="assistant_catalog"),
    path("ai-xarajat/", assistant_views.assistant_usage, name="assistant_usage"),
    path("variant/<int:pk>/ochirish/", views.quote_delete, name="quote_delete"),
    path("fayl/<str:kind>/<int:pk>/", views.private_file, name="private_file"),
    # Buyurtmalar
    path("buyurtmalar/", views.order_list, name="order_list"),
    path("buyurtmalar/<int:pk>/", views.order_detail, name="order"),
    path("buyurtmalar/<int:pk>/holat/", views.order_transition, name="order_transition"),
    path("buyurtmalar/<int:pk>/tasdiq/", views.order_confirm, name="order_confirm"),
    path("buyurtmalar/<int:pk>/foiz/", views.order_advance_percent, name="order_advance_percent"),
    path("buyurtmalar/<int:pk>/tolov/", views.order_payment, name="order_payment"),
    path("tolov/<int:pk>/bekor/", views.payment_void, name="payment_void"),
    # Statik QR orqali to'lov: mijoz xabarlari (chek) va QR kodlar
    path("tolov-xabarlari/", payment_views.claim_list, name="payment_claims"),
    path("tolov-xabarlari/<int:pk>/tasdiqlash/", payment_views.claim_confirm, name="payment_claim_confirm"),
    path("tolov-xabarlari/<int:pk>/rad/", payment_views.claim_reject, name="payment_claim_reject"),
    path("qr-kodlar/", payment_views.qr_list, name="payment_qrs"),
    path("qr-kodlar/<int:pk>/", payment_views.qr_edit, name="payment_qr_edit"),
    path("qr-kodlar/<int:pk>/ochirish/", payment_views.qr_delete, name="payment_qr_delete"),
    path("buyurtmalar/<int:pk>/oldindan-tolov/", views.order_confirm_advance, name="order_confirm_advance"),
    path("buyurtmalar/<int:pk>/yetkazish-narxi/", views.order_delivery_fee, name="order_delivery_fee"),
    path("buyurtmalar/<int:pk>/jonatish/", views.order_shipment, name="order_shipment"),
    path("buyurtmalar/<int:pk>/bekor/hisob/", views.order_cancel_preview, name="order_cancel_preview"),
    path("buyurtmalar/<int:pk>/bekor/", views.order_cancel, name="order_cancel"),
    path("buyurtmalar/<int:pk>/bekor/qaytarildi/", views.order_cancel_refunded, name="order_cancel_refunded"),
    path("buyurtmalar/<int:pk>/qaytarish/", views.return_create, name="return_create"),
    path("buyurtmalar/<int:pk>/izoh/", views.order_note, name="order_note"),
    path("qaytarish/<int:pk>/qaror/", views.return_decide, name="return_decide"),
    path("qaytarish/<int:pk>/qaytarildi/", views.return_refunded, name="return_refunded"),
    path("buyurtma-qism/<int:pk>/katalogga/", views.item_to_catalog, name="item_to_catalog"),
    # Sozlamalar
    path("bayramlar/", views.holidays, name="holidays"),
    path("bayramlar/<int:pk>/ochirish/", views.holiday_delete, name="holiday_delete"),
    path("kurslar/", views.rates, name="rates"),
    path("kurslar/<int:pk>/ochirish/", views.rate_delete, name="rate_delete"),
    path("sozlamalar/", staff_views.business_settings, name="settings"),
    # Xodimlar (faqat ega)
    path("xodimlar/", staff_views.staff_list, name="staff"),
    path("xodimlar/yangi/", staff_views.staff_add, name="staff_add"),
    path("xodimlar/<int:pk>/", staff_views.staff_edit, name="staff_edit"),
    path("xodimlar/<int:pk>/faollik/", staff_views.staff_toggle_active, name="staff_toggle_active"),
    path("xodimlar/<int:pk>/parol/", staff_views.staff_password, name="staff_password"),
    path("xodimlar/<int:pk>/yangi-parol/", staff_views.staff_password_shown, name="staff_password_shown"),
]
