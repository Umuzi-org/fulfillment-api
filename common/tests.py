import json
import logging
import os
from unittest.mock import MagicMock, patch

from django.core.exceptions import ImproperlyConfigured
from django.test import RequestFactory
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import Account
from common.auth import ServiceJWTAuthentication
from common.clients import (
    account_has_history,
    account_movements_in_use,
    account_orders_in_use,
    fetch_active_products,
    product_is_on_an_order,
    product_orders_in_use,
)
from common.fields import ExternalIdField
from common.logging import JsonFormatter
from config.deletion import ServiceUnavailable
from config.settings import (
    env_flag,
    read_allowed_hosts,
    read_debug,
    read_secret_key,
    read_service,
)
from inventory.models import Product, StockMovement, Warehouse


class FieldAndLogTests(SimpleTestCase):
    def test_external_id_stores_a_primary_key(self):
        class Record:
            pk = 7

        field = ExternalIdField()
        self.assertEqual(field.get_prep_value(Record()), 7)
        self.assertEqual(field.get_prep_value(3), 3)
        self.assertIsNone(field.get_prep_value(None))

    def test_json_formatter_includes_an_exception(self):
        formatter = JsonFormatter()
        try:
            raise RuntimeError("boom")
        except RuntimeError:
            record = logging.LogRecord(
                "common",
                logging.ERROR,
                __file__,
                1,
                "failed",
                (),
                __import__("sys").exc_info(),
            )
        payload = json.loads(formatter.format(record))
        self.assertEqual(payload["message"], "failed")
        self.assertIn("boom", payload["exception"])

    def test_production_secret_and_service_name_are_checked(self):
        with patch.dict(os.environ, {"DJANGO_SECRET_KEY": ""}, clear=False):
            with self.assertRaises(ImproperlyConfigured):
                read_secret_key(False)
        development_key = (
            "django-insecure-e^t3z1a%n+ta&*9iaivnbkn7_"
            "c5wihpbp@f9kc712k%h^ujf5^"
        )
        with patch.dict(
            os.environ,
            {"DJANGO_SECRET_KEY": development_key},
            clear=False,
        ):
            with self.assertRaises(ImproperlyConfigured):
                read_secret_key(False)
        with patch.dict(os.environ, {"SERVICE": "billing"}, clear=False):
            with self.assertRaises(ImproperlyConfigured):
                read_service()
        with patch.dict(
            os.environ,
            {
                "DJANGO_DEBUG": "false",
                "DJANGO_ALLOWED_HOSTS": "api.example.com",
            },
            clear=False,
        ):
            self.assertFalse(env_flag("DJANGO_DEBUG", True))
            self.assertFalse(read_debug())
            self.assertEqual(read_allowed_hosts(), ["api.example.com"])


class MetricsAndHealthTests(TestCase):
    def test_live_and_metrics_endpoints(self):
        live = self.client.get("/health/live/")
        ready = self.client.get("/health/ready/")
        metrics = self.client.get("/metrics/")
        page = self.client.get("/")

        self.assertEqual(live.status_code, 200)
        self.assertEqual(live.json()["status"], "ok")
        self.assertEqual(ready.status_code, 200)
        self.assertEqual(ready.json()["database"], "ok")
        self.assertEqual(metrics.status_code, 200)
        self.assertIn("http_requests_total", metrics.content.decode())
        self.assertContains(page, "Fulfilment desk")


class ServiceTokenTests(SimpleTestCase):
    def test_inventory_trusts_role_claims(self):
        token = AccessToken()
        token["user_id"] = 9
        token["role"] = "ADMIN"
        token["email"] = "lead@example.com"

        user = ServiceJWTAuthentication().get_user(token)

        self.assertEqual(user.pk, 9)
        self.assertEqual(user.role, "ADMIN")
        self.assertEqual(str(user), "lead@example.com")

    def test_token_without_a_user_id_is_rejected(self):
        from rest_framework_simplejwt.exceptions import AuthenticationFailed

        with self.assertRaises(AuthenticationFailed):
            ServiceJWTAuthentication().get_user({})


@override_settings(
    INTER_SERVICE_MODE="http",
    SERVICE_TOKEN="secret",
    INVENTORY_BASE_URL="http://inventory:8000",
    ORDERS_BASE_URL="http://orders:8000",
)
class RemoteClientTests(SimpleTestCase):
    def test_account_history_asks_both_services(self):
        def side_effect(url, headers, timeout):
            response = MagicMock()
            response.status_code = 200
            response.json.return_value = {"in_use": "orders" in url}
            return response

        with patch(
            "common.clients.requests.get",
            side_effect=side_effect,
        ) as get:
            self.assertTrue(account_has_history(4))

        self.assertEqual(get.call_count, 2)
        token = get.call_args.kwargs["headers"]["X-Service-Token"]
        self.assertEqual(token, "secret")

    def test_a_down_service_is_reported(self):
        import requests

        with patch(
            "common.clients.requests.get",
            side_effect=requests.ConnectionError("down"),
        ):
            with self.assertRaises(ServiceUnavailable):
                product_is_on_an_order(3)

    def test_product_lookup_skips_a_missing_product(self):
        def side_effect(url, headers, timeout):
            response = MagicMock()
            if url.endswith("/8/"):
                response.status_code = 404
                return response
            response.status_code = 200
            response.json.return_value = {"id": 2, "unit_price": "4.50"}
            return response

        with patch("common.clients.requests.get", side_effect=side_effect):
            found = fetch_active_products([8, 2], "Bearer token")

        self.assertEqual(set(found), {2})
        self.assertEqual(str(found[2].unit_price), "4.50")

    def test_a_real_secret_is_accepted(self):
        with patch.dict(os.environ, {"DJANGO_SECRET_KEY": "ci-secret"}):
            self.assertEqual(read_secret_key(False), "ci-secret")

    def test_a_failing_product_response_is_reported(self):
        response = MagicMock()
        response.status_code = 503
        with patch("common.clients.requests.get", return_value=response):
            with self.assertRaises(ServiceUnavailable):
                fetch_active_products([2], "")

    def test_a_failing_history_response_is_reported(self):
        response = MagicMock()
        response.status_code = 503
        with patch("common.clients.requests.get", return_value=response):
            with self.assertRaises(ServiceUnavailable):
                account_has_history(4)


class InternalProbeTests(TestCase):
    def setUp(self):
        self.account = Account.objects.create_user(
            "keeper@example.com",
            "correct-horse",
        )
        self.warehouse = Warehouse.objects.create(
            name="Main",
            location="Dock 1",
            capacity=10,
        )
        self.product = Product.objects.create(
            sku="CRATE-1",
            name="Crate",
            unit_price="5.00",
        )

    def test_probe_requires_the_service_token(self):
        request = RequestFactory().get("/internal/accounts/1/")
        response = account_movements_in_use(request, 1)
        self.assertEqual(response.status_code, 401)

    @override_settings(SERVICE_TOKEN="secret")
    def test_probe_reports_a_recorded_movement(self):
        StockMovement.objects.create(
            account=self.account,
            product=self.product,
            warehouse=self.warehouse,
            direction=StockMovement.Direction.IN,
            quantity=1,
        )
        request = RequestFactory().get(
            "/internal/accounts/1/",
            HTTP_X_SERVICE_TOKEN="secret",
        )
        response = account_movements_in_use(request, self.account.id)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(json.loads(response.content)["in_use"])

    @override_settings(SERVICE_TOKEN="secret")
    def test_order_probes_report_use(self):
        from orders.models import FulfillmentOrder, OrderLine

        order = FulfillmentOrder.objects.create(account=self.account.id)
        OrderLine.objects.create(
            order=order,
            product=self.product.id,
            quantity=1,
            unit_price="5.00",
        )
        request = RequestFactory().get(
            "/",
            HTTP_X_SERVICE_TOKEN="secret",
        )
        orders = account_orders_in_use(request, self.account.id)
        products = product_orders_in_use(request, self.product.id)
        self.assertTrue(json.loads(orders.content)["in_use"])
        self.assertTrue(json.loads(products.content)["in_use"])


class ServiceRouteTests(SimpleTestCase):
    def test_each_service_publishes_its_own_routes(self):
        from config.urls_accounts import urlpatterns as accounts_routes
        from config.urls_inventory import urlpatterns as inventory_routes
        from config.urls_orders import urlpatterns as order_routes

        def text(patterns):
            found = []
            for pattern in patterns:
                found.append(str(pattern.pattern))
                nested = getattr(pattern, "url_patterns", None)
                if nested:
                    found.append(text(nested))
            return " ".join(found)

        self.assertIn("health/live/", text(accounts_routes))
        inventory = text(inventory_routes)
        orders = text(order_routes)
        self.assertIn("internal/accounts/<int:account_id>/", inventory)
        self.assertIn("internal/products/<int:product_id>/", orders)
        self.assertNotIn("internal/products/", inventory)
