import secrets
from decimal import Decimal

import requests
from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from config.deletion import ServiceUnavailable


class RemoteProduct:
    def __init__(self, pk, unit_price):
        self.pk = pk
        self.unit_price = Decimal(unit_price)


def service_token_matches(request):
    expected = getattr(settings, "SERVICE_TOKEN", "")
    provided = request.headers.get("X-Service-Token", "")
    if not expected or not provided:
        return False
    return secrets.compare_digest(provided, expected)


def reject_service_call(request):
    if service_token_matches(request):
        return None
    return JsonResponse(
        {
            "error": {
                "code": "not_authenticated",
                "message": "A service token is required.",
                "details": {},
            }
        },
        status=401,
    )


def _local_mode():
    return getattr(settings, "INTER_SERVICE_MODE", "local") == "local"


def _get_json(url, headers):
    try:
        response = requests.get(url, headers=headers, timeout=3)
    except requests.RequestException as exc:
        raise ServiceUnavailable(
            "A downstream service is unavailable."
        ) from exc
    if response.status_code != 200:
        raise ServiceUnavailable("A downstream service is unavailable.")
    return response.json()


def fetch_active_products(product_ids, authorization):
    if _local_mode():
        from inventory.models import Product

        return {
            product.pk: product
            for product in Product.objects.filter(
                pk__in=product_ids,
                is_active=True,
            )
        }
    found = {}
    headers = {"Authorization": authorization} if authorization else {}
    base = settings.INVENTORY_BASE_URL.rstrip("/")
    for product_id in product_ids:
        try:
            response = requests.get(
                f"{base}/api/products/{product_id}/",
                headers=headers,
                timeout=3,
            )
        except requests.RequestException as exc:
            raise ServiceUnavailable(
                "The inventory service is unavailable."
            ) from exc
        if response.status_code == 404:
            continue
        if response.status_code != 200:
            raise ServiceUnavailable(
                "The inventory service is unavailable."
            )
        body = response.json()
        found[body["id"]] = RemoteProduct(body["id"], body["unit_price"])
    return found


def _remote_in_use(base_url, path):
    body = _get_json(
        f"{base_url.rstrip('/')}{path}",
        {"X-Service-Token": settings.SERVICE_TOKEN},
    )
    return bool(body.get("in_use"))


def account_has_history(account_id):
    if _local_mode():
        from inventory.models import StockMovement
        from orders.models import FulfillmentOrder

        return (
            StockMovement.objects.filter(account=account_id).exists()
            or FulfillmentOrder.objects.filter(account=account_id).exists()
        )
    return (
        _remote_in_use(
            settings.INVENTORY_BASE_URL,
            f"/internal/accounts/{account_id}/",
        )
        or _remote_in_use(
            settings.ORDERS_BASE_URL,
            f"/internal/accounts/{account_id}/",
        )
    )


def product_is_on_an_order(product_id):
    if _local_mode():
        from orders.models import OrderLine

        return OrderLine.objects.filter(product=product_id).exists()
    return _remote_in_use(
        settings.ORDERS_BASE_URL,
        f"/internal/products/{product_id}/",
    )


@require_GET
def account_movements_in_use(request, account_id):
    rejected = reject_service_call(request)
    if rejected is not None:
        return rejected
    from inventory.models import StockMovement

    in_use = StockMovement.objects.filter(account=account_id).exists()
    return JsonResponse({"in_use": in_use})


@require_GET
def account_orders_in_use(request, account_id):
    rejected = reject_service_call(request)
    if rejected is not None:
        return rejected
    from orders.models import FulfillmentOrder

    in_use = FulfillmentOrder.objects.filter(account=account_id).exists()
    return JsonResponse({"in_use": in_use})


@require_GET
def product_orders_in_use(request, product_id):
    rejected = reject_service_call(request)
    if rejected is not None:
        return rejected
    from orders.models import OrderLine

    in_use = OrderLine.objects.filter(product=product_id).exists()
    return JsonResponse({"in_use": in_use})
