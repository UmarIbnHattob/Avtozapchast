"""Bot handlerlari. Tartib muhim: menejer → umumiy → so'rov → buyurtmalar → qolgan matn."""


def get_routers():
    from . import common, fallback, manager, orders, request

    return [manager.router, common.router, request.router, orders.router, fallback.router]
