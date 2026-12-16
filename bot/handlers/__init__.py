"""Bot handlerlari. Tartib muhim: menejer → umumiy → buyurtmalar → so'rov → qolgan matn.

Buyurtmalar routeri so'rovdan oldin: FSM ichida ham "📦 Mening buyurtmalarim" va /orders buyruq sifatida
ishlaydi (so'rov routerining matn handlerlari ularni qism nomi deb olmaydi).
"""


def get_routers():
    from . import common, fallback, manager, orders, request

    return [manager.router, common.router, orders.router, request.router, fallback.router]
