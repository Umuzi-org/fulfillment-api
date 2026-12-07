from django.urls import path

from common.clients import account_orders_in_use, product_orders_in_use
from config.service_urls import service_urlpatterns

from orders import urls as order_urls

urlpatterns = service_urlpatterns(
    "orders",
    order_urls.urlpatterns,
    [
        path(
            "internal/accounts/<int:account_id>/",
            account_orders_in_use,
        ),
        path(
            "internal/products/<int:product_id>/",
            product_orders_in_use,
        ),
    ],
)

handler404 = "config.exceptions.not_found"
handler500 = "config.exceptions.server_error"
