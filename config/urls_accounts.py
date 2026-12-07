from config.service_urls import service_urlpatterns

from accounts import urls as account_urls

urlpatterns = service_urlpatterns(
    "accounts",
    account_urls.urlpatterns,
    [],
)

handler404 = "config.exceptions.not_found"
handler500 = "config.exceptions.server_error"
