# Inventory and Supply Chain Fulfilment API

JSON API for warehouses, products, stock movements, accounts, and fulfillment orders.

Repository: [https://github.com/Umuzi-org/fulfillment-api](https://github.com/Umuzi-org/fulfillment-api)

Continuous integration: [https://github.com/Umuzi-org/fulfillment-api/actions](https://github.com/Umuzi-org/fulfillment-api/actions)

The workflow lints the project, runs the tests, and fails when measured coverage is below 80%. It then builds the Docker image and tags it `fulfilment-api` on the runner. That image is not published to a registry, so there is no Docker Hub link.

The interactive reference is the Swagger UI at [http://localhost:8000/api/docs/](http://localhost:8000/api/docs/) once the API is running. The OpenAPI document is at [http://localhost:8000/api/schema/](http://localhost:8000/api/schema/).

## Setup

From this directory:

```bash
docker compose up
```

That starts PostgreSQL and the API. The API waits until the database accepts connections, applies migrations, and listens on port 8000. The local database name, user, and password are `fulfilment`.

Create the first admin. Further accounts are created through the API.

```bash
docker compose exec web python manage.py createsuperuser
```

The prompt asks for an email and a password. `GET http://localhost:8000/health/` returns `{"status": "ok", "database": "ok", ...}` when the service and the database are up.

## Requests

Replace the email and password with the admin you just created. The login response includes `access`. Send that value as `Authorization: Bearer <access>` on the calls below.

```bash
curl -s -X POST http://localhost:8000/api/auth/token/ \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@example.com", "password": "your-password"}'
```

Warehouses. An admin creates one. Any signed-in user can list them.

```bash
curl -s -X POST http://localhost:8000/api/warehouses/ \
  -H "Authorization: Bearer <access>" \
  -H "Content-Type: application/json" \
  -d '{"name": "Main", "location": "Dock 1", "capacity": 100}'
```

Products. `warehouses` is a list of warehouse ids. The server owns `stock_quantity`.

```bash
curl -s -X POST http://localhost:8000/api/products/ \
  -H "Authorization: Bearer <access>" \
  -H "Content-Type: application/json" \
  -d '{"sku": "CRATE-1", "name": "Crate", "unit_price": "12.50", "warehouses": [1]}'
```

Stock movements. `IN` adds to the product quantity and `OUT` subtracts from it. The account is the signed-in admin.

```bash
curl -s -X POST http://localhost:8000/api/stock-movements/ \
  -H "Authorization: Bearer <access>" \
  -H "Content-Type: application/json" \
  -d '{"product": 1, "warehouse": 1, "direction": "IN", "quantity": 10}'
```

Accounts. An admin creates the next account. The password is write-only.

```bash
curl -s -X POST http://localhost:8000/api/accounts/ \
  -H "Authorization: Bearer <access>" \
  -H "Content-Type: application/json" \
  -d '{"email": "ada@example.com", "password": "correct-horse-battery", "role": "STANDARD"}'
```

Orders. The account is the signed-in user. Each line's price is copied from the product. The client does not send `unit_price`.

```bash
curl -s -X POST http://localhost:8000/api/orders/ \
  -H "Authorization: Bearer <access>" \
  -H "Content-Type: application/json" \
  -d '{"lines": [{"product": 1, "quantity": 2}]}'
```

Use the ids from the create responses in place of `1`.

## Changes and removals

These rules keep stock, authorship, and fulfilment history consistent. A refused removal returns `409` with `"code": "conflict"`. A refused edit returns `400` with `"code": "validation_error"`.

**Accounts.** A person may change their own email and password. Only an admin may change `role`, create an account, or delete one. An admin cannot delete their own account. An account that recorded a stock movement or placed an order cannot be deleted: those rows keep a foreign key to the person (`on_delete=PROTECT`).

**Stock movements.** A movement is a ledger row. Creating it is what changes `Product.stock_quantity`. An admin may change the `note` afterwards. `product`, `warehouse`, `direction`, `quantity`, and `account` stay as recorded, including on `PUT`. To correct a quantity, post another movement. An admin may delete a movement, and that delete reverses its effect in the same transaction: deleting `IN` subtracts the quantity, and deleting `OUT` adds it back. If reversing an `IN` would push stock below zero, the movement stays and stock is unchanged. A standard user can read movements and cannot create, update, or delete them.

**Orders.** Lines and the opening `PENDING` status are fixed when the order is created. A standard user may only move their own pending order to `CANCELLED`. An admin may set any status. `DELETE` removes a pending order and its lines. That is for an order that should not have been recorded. `PATCH` to `CANCELLED` keeps the record. A picked, shipped, delivered, or cancelled order cannot be deleted. A standard user can delete only their own pending order. Another person's order is not visible to them.

**Products and warehouses.** Any signed-in user can read them. Only an admin can create, update, or delete them. `stock_quantity` is not writable; stock changes go through movements. Deleting a product that has a stock movement or an order line is refused. Deleting a warehouse that has a stock movement is refused.

```bash
curl -s -X PATCH http://localhost:8000/api/stock-movements/1/ \
  -H "Authorization: Bearer <access>" \
  -H "Content-Type: application/json" \
  -d '{"note": "checked"}'

curl -s -X DELETE http://localhost:8000/api/stock-movements/1/ \
  -H "Authorization: Bearer <access>"

curl -s -X DELETE http://localhost:8000/api/orders/1/ \
  -H "Authorization: Bearer <access>"

curl -s -X DELETE http://localhost:8000/api/accounts/2/ \
  -H "Authorization: Bearer <access>"
```

## Indexes

These indexes match the lookups the API makes.

| Index | Columns | Why it is there |
| --- | --- | --- |
| Unique on `Account.email` | `email` | Login and account lookup use the email, and two accounts cannot share one. |
| Unique on `Product.sku` | `sku` | A product is identified by its stock code, and that code is used when a product is created. |
| `product_is_active_idx` | `Product.is_active` | The catalogue for a standard user is the set of active products. |
| `order_account_status_idx` | `FulfillmentOrder.account`, `status` | A person's order list is filtered by owner, and cancellation depends on the order still being `PENDING`. |
| `order_created_at_idx` | `FulfillmentOrder.created_at` | Order lists are ordered by when the order was placed. |
| `movement_product_created_idx` | `StockMovement.product`, `created_at` | A product's stock history is read for that product, in time order. |

## Coverage

Local run of the CI test step on 7 December 2026:

```text
pytest --cov --cov-report=term-missing
73 passed
Required test coverage of 80.0% reached. Total coverage: 100.00%
```

`flake8` reported no issues on that same run, and `docker build --tag fulfilment-api .` completed locally. The line-by-line table is in [reports/coverage.txt](reports/coverage.txt). GitHub Actions prints this report in the job summary and uploads `reports/coverage.txt` and `coverage.xml` as the `coverage-report` artifact.
