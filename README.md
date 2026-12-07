# Inventory and Supply Chain Fulfilment API

JSON API for warehouses, products, stock movements, accounts, and fulfillment orders.

Repository: [https://github.com/Umuzi-org/fulfillment-api](https://github.com/Umuzi-org/fulfillment-api)

Continuous integration: [https://github.com/Umuzi-org/fulfillment-api/actions](https://github.com/Umuzi-org/fulfillment-api/actions)

The desk UI is at [http://localhost:8000/](http://localhost:8000/) once Compose is up. Service docs are at [http://localhost:8000/docs/accounts/](http://localhost:8000/docs/accounts/), [http://localhost:8000/docs/inventory/](http://localhost:8000/docs/inventory/), and [http://localhost:8000/docs/orders/](http://localhost:8000/docs/orders/). HTTPS is on [https://localhost:8443/](https://localhost:8443/) with the gateway's local certificate.

Images published from `main` are `ghcr.io/umuzi-org/fulfilment-api`, `ghcr.io/umuzi-org/fulfilment-gateway`, and `ghcr.io/umuzi-org/fulfilment-frontend`. There is no Docker Hub repository.

## Services

Accounts, inventory, and orders are separate processes with separate PostgreSQL databases. The browser and the curl examples talk only to the gateway. Inventory and orders trust the JWT issued by accounts (`role` and `email` are claims). An account id or a product id stored in another service is an integer, not a foreign key.

| Service | Owns | Database |
| --- | --- | --- |
| accounts | login, accounts | `accounts` |
| inventory | warehouses, products, stock movements | `inventory` |
| orders | fulfillment orders and lines | `orders` |
| gateway | TLS, routing | — |
| frontend | the desk UI | — |

Before it deletes an account, accounts asks inventory and orders whether that id is still in use. Before it deletes a product, inventory asks orders whether a line still points at it. Stock movements stay inside inventory, so reversing a movement still happens in one database transaction. `DELETE` of a pending order stays inside orders.

`/health/live/` answers without touching the database. `/health/ready/` checks the database. `/metrics/` is Prometheus text. Structured logs are JSON on stdout. Prometheus and Alertmanager are part of Compose, and the alert rules are in `deploy/monitoring/alerts.yml`.

## Setup

From this directory:

```bash
docker compose up --build
```

That starts three databases, three API processes, the desk, the gateway, Prometheus, and Alertmanager. Each API container waits for its database, applies its own migrations, then serves with gunicorn. The local database user and password are `fulfilment`.

Create the first admin. Further accounts are created through the API or the desk.

```bash
docker compose exec accounts python manage.py createsuperuser
```

The prompt asks for an email and a password. `GET http://localhost:8000/health/ready` returns `{"status":"ok","gateway":"ok"}` when the gateway is up. Each service reports its own database at `http://accounts:8000/health/ready/` inside the Compose network.

For a one-process checkout without Docker, set nothing and run `python manage.py migrate` then `python manage.py runserver`. That mode keeps all three apps in one process and resolves cross-service checks in process. Compose sets `INTER_SERVICE_MODE=http`.

## Production and delivery

CI runs on push and on pull requests. It lints, audits dependencies with `pip-audit`, runs the suite against PostgreSQL, and fails when coverage is below 80%. It then builds the three images and fails the job on an unfixed critical image vulnerability. A push to `main` publishes the images to GHCR, validates `deploy/k8s`, and applies them when the `KUBE_CONFIG` secret is set.

The production workflow is [CD](https://github.com/Umuzi-org/fulfillment-api/actions/workflows/cd.yml). Run it with `deploy` or `rollback`. Rollback uses `deploy/rollback.sh`, which undoes the gateway, frontend, accounts, inventory, and orders deployments.

`DJANGO_DEBUG` is false in Compose and in the manifests. Set `DJANGO_SECRET_KEY` and `SERVICE_TOKEN` before a real cluster; the values in `deploy/k8s/secret.yaml` are placeholders. Replace them. TLS terminates at the gateway. The API processes stay on HTTP inside the network and read `X-Forwarded-Proto`.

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

**Accounts.** A person may change their own email and password. Only an admin may change `role`, create an account, or delete one. An admin cannot delete their own account. An account that recorded a stock movement or placed an order cannot be deleted. Accounts asks the other two services before it removes the row, because those services only store the account id.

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

Local run of the CI test step on 7 December 2026, against SQLite. CI runs the same suite against PostgreSQL.

```text
pytest --cov --cov-report=term-missing
90 passed
flake8: no issues
Required test coverage of 80.0% reached. Total coverage: 99.00%
```

The line-by-line table is in [reports/coverage.txt](reports/coverage.txt). GitHub Actions prints this report in the job summary and uploads `reports/coverage.txt` and `coverage.xml` as the `coverage-report` artifact.
