from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import Account, Role
from inventory.models import Product, StockMovement, Warehouse
from orders.models import FulfillmentOrder, OrderLine


class StockMovementTests(TestCase):
    def setUp(self):
        self.account = Account.objects.create_user(
            "keeper@example.com",
            "correct-horse",
        )
        self.warehouse = Warehouse.objects.create(
            name="Main",
            location="Dock 1",
            capacity=100,
        )
        self.product = Product.objects.create(
            sku="CRATE-1",
            name="Crate",
            unit_price="5.00",
            stock_quantity=0,
        )

    def test_in_increases_stock(self):
        StockMovement.objects.create(
            account=self.account,
            product=self.product,
            warehouse=self.warehouse,
            direction=StockMovement.Direction.IN,
            quantity=4,
        )

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)

    def test_out_decreases_stock(self):
        StockMovement.objects.create(
            account=self.account,
            product=self.product,
            warehouse=self.warehouse,
            direction=StockMovement.Direction.IN,
            quantity=4,
        )
        StockMovement.objects.create(
            account=self.account,
            product=self.product,
            warehouse=self.warehouse,
            direction=StockMovement.Direction.OUT,
            quantity=3,
        )

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 1)

    def test_out_larger_than_stock_is_rejected(self):
        StockMovement.objects.create(
            account=self.account,
            product=self.product,
            warehouse=self.warehouse,
            direction=StockMovement.Direction.IN,
            quantity=2,
        )

        with self.assertRaises(ValidationError):
            StockMovement.objects.create(
                account=self.account,
                product=self.product,
                warehouse=self.warehouse,
                direction=StockMovement.Direction.OUT,
                quantity=3,
            )

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 2)
        self.assertEqual(StockMovement.objects.count(), 1)

    def test_saving_an_existing_movement_does_not_move_stock_again(self):
        movement = StockMovement.objects.create(
            account=self.account,
            product=self.product,
            warehouse=self.warehouse,
            direction=StockMovement.Direction.IN,
            quantity=4,
        )

        movement.note = "received"
        movement.save()

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)
        self.assertEqual(str(self.warehouse), "Main")
        self.assertEqual(str(self.product), "CRATE-1 Crate")
        self.assertEqual(str(movement), "IN 4 CRATE-1 Crate")

    def test_unknown_direction_is_rejected(self):
        movement = StockMovement(
            account=self.account,
            product=self.product,
            warehouse=self.warehouse,
            direction="NOPE",
            quantity=1,
        )

        with self.assertRaises(ValidationError):
            movement.save()

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 0)
        self.assertEqual(StockMovement.objects.count(), 0)

    def test_delete_reverses_the_movement(self):
        received = StockMovement.objects.create(
            account=self.account,
            product=self.product,
            warehouse=self.warehouse,
            direction=StockMovement.Direction.IN,
            quantity=4,
        )
        shipped = StockMovement.objects.create(
            account=self.account,
            product=self.product,
            warehouse=self.warehouse,
            direction=StockMovement.Direction.OUT,
            quantity=1,
        )

        shipped.delete()
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)

        received.delete()
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 0)
        self.assertEqual(StockMovement.objects.count(), 0)

    def test_delete_in_is_rejected_when_the_stock_has_left(self):
        received = StockMovement.objects.create(
            account=self.account,
            product=self.product,
            warehouse=self.warehouse,
            direction=StockMovement.Direction.IN,
            quantity=4,
        )
        StockMovement.objects.create(
            account=self.account,
            product=self.product,
            warehouse=self.warehouse,
            direction=StockMovement.Direction.OUT,
            quantity=3,
        )

        with self.assertRaises(ValidationError):
            received.delete()

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 1)
        self.assertEqual(StockMovement.objects.count(), 2)

    def test_delete_unknown_direction_is_rejected(self):
        movement = StockMovement.objects.create(
            account=self.account,
            product=self.product,
            warehouse=self.warehouse,
            direction=StockMovement.Direction.IN,
            quantity=4,
        )
        StockMovement.objects.filter(pk=movement.pk).update(direction="NOPE")
        movement.refresh_from_db()

        with self.assertRaises(ValidationError):
            movement.delete()

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)
        self.assertTrue(StockMovement.objects.filter(pk=movement.pk).exists())


class WarehouseApiTests(APITestCase):
    def setUp(self):
        self.password = "correct-horse"
        self.standard = Account.objects.create_user(
            "standard@example.com",
            self.password,
        )
        self.admin = Account.objects.create_user(
            "admin@example.com",
            self.password,
            role=Role.ADMIN,
        )
        self.warehouse = Warehouse.objects.create(
            name="Main",
            location="Dock 1",
            capacity=100,
        )

    def authenticate(self, account):
        login = self.client.post(
            "/api/auth/token/",
            {"email": account.email, "password": self.password},
            format="json",
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {login.data['access']}"
        )

    def test_signed_in_user_can_list_and_retrieve(self):
        self.authenticate(self.standard)

        listing = self.client.get("/api/warehouses/")
        detail = self.client.get(f"/api/warehouses/{self.warehouse.id}/")

        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(listing.data["count"], 1)
        self.assertEqual(listing.data["results"][0]["name"], "Main")
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data["location"], "Dock 1")

    def test_anonymous_user_cannot_list(self):
        response = self.client.get("/api/warehouses/")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.data["error"]["code"], "not_authenticated")

    def test_standard_user_cannot_change_warehouses(self):
        self.authenticate(self.standard)
        payload = {"name": "Annex", "location": "Dock 2", "capacity": 10}

        created = self.client.post("/api/warehouses/", payload, format="json")
        updated = self.client.patch(
            f"/api/warehouses/{self.warehouse.id}/",
            {"name": "Renamed"},
            format="json",
        )
        deleted = self.client.delete(f"/api/warehouses/{self.warehouse.id}/")

        self.assertEqual(created.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(updated.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(deleted.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(created.data["error"]["code"], "permission_denied")
        self.assertTrue(
            Warehouse.objects.filter(pk=self.warehouse.id).exists()
        )

    def test_admin_can_create_update_and_delete(self):
        self.authenticate(self.admin)

        created = self.client.post(
            "/api/warehouses/",
            {"name": "Annex", "location": "Dock 2", "capacity": 10},
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        warehouse_id = created.data["id"]

        updated = self.client.patch(
            f"/api/warehouses/{warehouse_id}/",
            {"capacity": 25},
            format="json",
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(updated.data["capacity"], 25)

        deleted = self.client.delete(f"/api/warehouses/{warehouse_id}/")
        self.assertEqual(deleted.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Warehouse.objects.filter(pk=warehouse_id).exists())

    def test_admin_cannot_delete_a_warehouse_with_stock_history(self):
        self.authenticate(self.admin)
        product = Product.objects.create(
            sku="CRATE-9",
            name="Crate",
            unit_price="1.00",
        )
        StockMovement.objects.create(
            account=self.admin,
            product=product,
            warehouse=self.warehouse,
            direction=StockMovement.Direction.IN,
            quantity=1,
        )

        response = self.client.delete(
            f"/api/warehouses/{self.warehouse.id}/"
        )

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], "conflict")
        self.assertTrue(
            Warehouse.objects.filter(pk=self.warehouse.id).exists()
        )


class ProductApiTests(APITestCase):
    def setUp(self):
        self.password = "correct-horse"
        self.standard = Account.objects.create_user(
            "standard@example.com",
            self.password,
        )
        self.admin = Account.objects.create_user(
            "admin@example.com",
            self.password,
            role=Role.ADMIN,
        )
        self.warehouse = Warehouse.objects.create(
            name="Main",
            location="Dock 1",
            capacity=100,
        )
        self.active = Product.objects.create(
            sku="CRATE-1",
            name="Crate",
            unit_price="12.50",
        )
        self.inactive = Product.objects.create(
            sku="CRATE-2",
            name="Old crate",
            unit_price="4.00",
            is_active=False,
        )
        self.active.warehouses.add(self.warehouse)

    def authenticate(self, account):
        login = self.client.post(
            "/api/auth/token/",
            {"email": account.email, "password": self.password},
            format="json",
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {login.data['access']}"
        )

    def test_standard_user_sees_only_active_products(self):
        self.authenticate(self.standard)

        listing = self.client.get("/api/products/")
        active = self.client.get(f"/api/products/{self.active.id}/")
        inactive = self.client.get(f"/api/products/{self.inactive.id}/")

        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [product["sku"] for product in listing.data["results"]],
            ["CRATE-1"],
        )
        self.assertEqual(active.status_code, status.HTTP_200_OK)
        self.assertEqual(active.data["warehouses"], [self.warehouse.id])
        self.assertEqual(inactive.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(inactive.data["error"]["code"], "not_found")

    def test_admin_sees_inactive_products(self):
        self.authenticate(self.admin)

        listing = self.client.get("/api/products/")
        inactive = self.client.get(f"/api/products/{self.inactive.id}/")

        self.assertEqual(
            [product["sku"] for product in listing.data["results"]],
            ["CRATE-1", "CRATE-2"],
        )
        self.assertEqual(inactive.status_code, status.HTTP_200_OK)
        self.assertFalse(inactive.data["is_active"])

    def test_anonymous_user_cannot_list_products(self):
        response = self.client.get("/api/products/")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_standard_user_cannot_change_products(self):
        self.authenticate(self.standard)

        response = self.client.post(
            "/api/products/",
            {"sku": "NEW-1", "name": "New", "unit_price": "1.00"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.data["error"]["code"], "permission_denied")

    def test_admin_can_create_a_product_in_a_warehouse(self):
        self.authenticate(self.admin)

        created = self.client.post(
            "/api/products/",
            {
                "sku": "BOX-1",
                "name": "Box",
                "description": "Cardboard",
                "unit_price": "3.25",
                "warehouses": [self.warehouse.id],
            },
            format="json",
        )

        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.assertEqual(created.data["stock_quantity"], 0)
        self.assertEqual(created.data["warehouses"], [self.warehouse.id])
        product = Product.objects.get(sku="BOX-1")
        self.assertEqual(list(product.warehouses.all()), [self.warehouse])

    def test_admin_create_rejects_a_negative_price(self):
        self.authenticate(self.admin)

        response = self.client.post(
            "/api/products/",
            {"sku": "BOX-2", "name": "Box", "unit_price": "-1.00"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "validation_error")
        self.assertFalse(Product.objects.filter(sku="BOX-2").exists())

    def test_admin_can_update_and_delete_a_product(self):
        self.authenticate(self.admin)

        updated = self.client.patch(
            f"/api/products/{self.active.id}/",
            {
                "name": "Large crate",
                "unit_price": "15.00",
                "stock_quantity": 99,
            },
            format="json",
        )
        deleted = self.client.delete(f"/api/products/{self.inactive.id}/")

        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(updated.data["name"], "Large crate")
        self.assertEqual(updated.data["unit_price"], "15.00")
        self.assertEqual(updated.data["stock_quantity"], 0)
        self.active.refresh_from_db()
        self.assertEqual(self.active.name, "Large crate")
        self.assertEqual(self.active.stock_quantity, 0)
        self.assertEqual(deleted.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Product.objects.filter(pk=self.inactive.id).exists())

    def test_standard_user_cannot_update_or_delete_a_product(self):
        self.authenticate(self.standard)

        updated = self.client.patch(
            f"/api/products/{self.active.id}/",
            {"name": "Renamed"},
            format="json",
        )
        deleted = self.client.delete(f"/api/products/{self.active.id}/")

        self.assertEqual(updated.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(deleted.status_code, status.HTTP_403_FORBIDDEN)
        self.active.refresh_from_db()
        self.assertEqual(self.active.name, "Crate")

    def test_admin_cannot_delete_a_product_with_stock_history(self):
        self.authenticate(self.admin)
        StockMovement.objects.create(
            account=self.admin,
            product=self.active,
            warehouse=self.warehouse,
            direction=StockMovement.Direction.IN,
            quantity=2,
        )

        response = self.client.delete(f"/api/products/{self.active.id}/")

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], "conflict")
        self.assertTrue(Product.objects.filter(pk=self.active.id).exists())
        self.active.refresh_from_db()
        self.assertEqual(self.active.stock_quantity, 2)

    def test_admin_cannot_delete_a_product_that_is_on_an_order(self):
        self.authenticate(self.admin)
        order = FulfillmentOrder.objects.create(account=self.standard)
        OrderLine.objects.create(
            order=order,
            product=self.inactive,
            quantity=1,
            unit_price=self.inactive.unit_price,
        )

        response = self.client.delete(f"/api/products/{self.inactive.id}/")

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], "conflict")
        self.assertTrue(Product.objects.filter(pk=self.inactive.id).exists())


class StockMovementApiTests(APITestCase):
    def setUp(self):
        self.password = "correct-horse"
        self.standard = Account.objects.create_user(
            "standard@example.com",
            self.password,
        )
        self.admin = Account.objects.create_user(
            "admin@example.com",
            self.password,
            role=Role.ADMIN,
        )
        self.warehouse = Warehouse.objects.create(
            name="Main",
            location="Dock 1",
            capacity=100,
        )
        self.product = Product.objects.create(
            sku="CRATE-1",
            name="Crate",
            unit_price="5.00",
            stock_quantity=0,
        )

    def authenticate(self, account):
        login = self.client.post(
            "/api/auth/token/",
            {"email": account.email, "password": self.password},
            format="json",
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {login.data['access']}"
        )

    def test_admin_movement_changes_stock_and_records_the_admin(self):
        self.authenticate(self.admin)

        received = self.client.post(
            "/api/stock-movements/",
            {
                "product": self.product.id,
                "warehouse": self.warehouse.id,
                "direction": "IN",
                "quantity": 4,
                "note": "delivery",
            },
            format="json",
        )
        shipped = self.client.post(
            "/api/stock-movements/",
            {
                "product": self.product.id,
                "warehouse": self.warehouse.id,
                "direction": "OUT",
                "quantity": 3,
            },
            format="json",
        )

        self.product.refresh_from_db()
        self.assertEqual(received.status_code, status.HTTP_201_CREATED)
        self.assertEqual(received.data["account"], self.admin.id)
        self.assertEqual(shipped.status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.product.stock_quantity, 1)

    def test_outbound_movement_larger_than_stock_is_rejected(self):
        self.authenticate(self.admin)
        self.client.post(
            "/api/stock-movements/",
            {
                "product": self.product.id,
                "warehouse": self.warehouse.id,
                "direction": "IN",
                "quantity": 2,
            },
            format="json",
        )

        response = self.client.post(
            "/api/stock-movements/",
            {
                "product": self.product.id,
                "warehouse": self.warehouse.id,
                "direction": "OUT",
                "quantity": 3,
            },
            format="json",
        )

        self.product.refresh_from_db()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "validation_error")
        self.assertEqual(self.product.stock_quantity, 2)
        self.assertEqual(StockMovement.objects.count(), 1)

    def test_signed_in_user_can_list_movements(self):
        self.authenticate(self.admin)
        self.client.post(
            "/api/stock-movements/",
            {
                "product": self.product.id,
                "warehouse": self.warehouse.id,
                "direction": "IN",
                "quantity": 1,
            },
            format="json",
        )
        self.authenticate(self.standard)

        response = self.client.get("/api/stock-movements/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["direction"], "IN")

    def test_standard_user_cannot_create_a_movement(self):
        self.authenticate(self.standard)

        response = self.client.post(
            "/api/stock-movements/",
            {
                "product": self.product.id,
                "warehouse": self.warehouse.id,
                "direction": "IN",
                "quantity": 1,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(StockMovement.objects.count(), 0)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 0)

    def test_admin_can_change_the_note_and_not_the_ledger(self):
        self.authenticate(self.admin)
        created = self.client.post(
            "/api/stock-movements/",
            {
                "product": self.product.id,
                "warehouse": self.warehouse.id,
                "direction": "IN",
                "quantity": 4,
            },
            format="json",
        )
        url = f"/api/stock-movements/{created.data['id']}/"
        other = Product.objects.create(
            sku="CRATE-2",
            name="Other",
            unit_price="1.00",
        )
        annex = Warehouse.objects.create(
            name="Annex",
            location="Dock 2",
            capacity=5,
        )

        noted = self.client.patch(url, {"note": "checked"}, format="json")
        replaced = self.client.put(
            url,
            {
                "product": self.product.id,
                "warehouse": self.warehouse.id,
                "direction": "IN",
                "quantity": 4,
                "note": "recount",
            },
            format="json",
        )
        rejected = self.client.patch(
            url,
            {
                "product": other.id,
                "warehouse": annex.id,
                "direction": "OUT",
                "quantity": 1,
            },
            format="json",
        )

        self.assertEqual(noted.status_code, status.HTTP_200_OK)
        self.assertEqual(noted.data["note"], "checked")
        self.assertEqual(replaced.status_code, status.HTTP_200_OK)
        self.assertEqual(replaced.data["note"], "recount")
        self.assertEqual(replaced.data["quantity"], 4)
        self.assertEqual(rejected.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(rejected.data["error"]["code"], "validation_error")
        movement = StockMovement.objects.get(pk=created.data["id"])
        self.assertEqual(movement.product_id, self.product.id)
        self.assertEqual(movement.warehouse_id, self.warehouse.id)
        self.assertEqual(movement.direction, "IN")
        self.assertEqual(movement.quantity, 4)
        self.assertEqual(movement.note, "recount")
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 4)

    def test_admin_can_delete_a_movement_and_reverse_stock(self):
        self.authenticate(self.admin)
        received = self.client.post(
            "/api/stock-movements/",
            {
                "product": self.product.id,
                "warehouse": self.warehouse.id,
                "direction": "IN",
                "quantity": 4,
            },
            format="json",
        )
        shipped = self.client.post(
            "/api/stock-movements/",
            {
                "product": self.product.id,
                "warehouse": self.warehouse.id,
                "direction": "OUT",
                "quantity": 1,
            },
            format="json",
        )

        removed_out = self.client.delete(
            f"/api/stock-movements/{shipped.data['id']}/"
        )
        self.product.refresh_from_db()
        self.assertEqual(removed_out.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(self.product.stock_quantity, 4)

        removed_in = self.client.delete(
            f"/api/stock-movements/{received.data['id']}/"
        )
        self.product.refresh_from_db()
        self.assertEqual(removed_in.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(self.product.stock_quantity, 0)
        self.assertEqual(StockMovement.objects.count(), 0)

    def test_admin_cannot_reverse_stock_that_has_already_left(self):
        self.authenticate(self.admin)
        received = self.client.post(
            "/api/stock-movements/",
            {
                "product": self.product.id,
                "warehouse": self.warehouse.id,
                "direction": "IN",
                "quantity": 4,
            },
            format="json",
        )
        self.client.post(
            "/api/stock-movements/",
            {
                "product": self.product.id,
                "warehouse": self.warehouse.id,
                "direction": "OUT",
                "quantity": 3,
            },
            format="json",
        )

        response = self.client.delete(
            f"/api/stock-movements/{received.data['id']}/"
        )

        self.product.refresh_from_db()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "validation_error")
        self.assertEqual(self.product.stock_quantity, 1)
        self.assertEqual(StockMovement.objects.count(), 2)

    def test_standard_user_cannot_update_or_delete_a_movement(self):
        movement = StockMovement.objects.create(
            account=self.admin,
            product=self.product,
            warehouse=self.warehouse,
            direction=StockMovement.Direction.IN,
            quantity=2,
        )
        self.authenticate(self.standard)
        url = f"/api/stock-movements/{movement.id}/"

        updated = self.client.patch(url, {"note": "no"}, format="json")
        deleted = self.client.delete(url)

        self.assertEqual(updated.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(deleted.status_code, status.HTTP_403_FORBIDDEN)
        movement.refresh_from_db()
        self.assertEqual(movement.note, "")
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 2)

    def test_anonymous_user_cannot_change_a_movement(self):
        movement = StockMovement.objects.create(
            account=self.admin,
            product=self.product,
            warehouse=self.warehouse,
            direction=StockMovement.Direction.IN,
            quantity=1,
        )

        updated = self.client.patch(
            f"/api/stock-movements/{movement.id}/",
            {"note": "no"},
            format="json",
        )
        deleted = self.client.delete(f"/api/stock-movements/{movement.id}/")

        self.assertEqual(updated.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(deleted.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertTrue(StockMovement.objects.filter(pk=movement.id).exists())
