from django.urls import path

from common.clients import account_movements_in_use
from config.service_urls import service_urlpatterns

from inventory import urls as inventory_urls

urlpatterns = service_urlpatterns(
    "inventory",
    inventory_urls.urlpatterns,
    [
        path(
            "internal/accounts/<int:account_id>/",
            account_movements_in_use,
        ),
    ],
)

handler404 = "config.exceptions.not_found"
handler500 = "config.exceptions.server_error"
