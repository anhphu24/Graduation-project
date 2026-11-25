# Food Rescue architecture

## Current development runtime

```text
Customer/store browser -> independent React frontend -> local mock state
Django Admin/tests -> config.settings_greenfield -> accounts, stores,
                      catalog, recipes, coupons -> local PostgreSQL
```

The [independent React frontend](https://github.com/anhphu24/food-rescue-frontend) is the canonical customer/store UI and retains all 17 Japanese screens. Its demo actions do not reach Django. Django currently exposes Admin at `/admin/`; Admin registers Profile, Chain, Branch and Membership. The new business services and migrations implement Product Discovery -> AI Recipe -> Recipe Set -> Coupon -> Cashier Redemption. Issuing a coupon does not create an order or hold stock.

`manage.py`, `config/wsgi.py` and `config/asgi.py` now default to the self-contained `config.settings_greenfield`. That settings module accepts only the exact local development database and a fixed separate test database. `config.urls_greenfield` has only Admin. The old `config.settings` and `config.urls` were removed, and no legacy customer/store route is installed.

## Source and deployment boundary

The legacy `core`, `market`, `products`, `reservations`, customer/store Django templates and root static assets were removed after dependency checks. The root SQLite file was also removed after an identical checkpoint copy was verified. `accounts/services.py` no longer imports `reservations.Order`. Django Admin's own templates and static assets remain supplied by Django.

The old deployment workflow and scripts assumed SQLite backup/rollback and `/health/`, so they were retired from the source tree. No production database, backup, server or deployment was changed. This repository currently has no production deployment path. PostgreSQL production settings, React/static serving and rollback need a separate design before any release.

## Phase 3 interface

Reserve Django `/api/` for versioned JSON endpoints. Future React requests will need explicit auth/session and CSRF behavior, server-side Membership checks, and success/error/loading/empty states. No API or React-to-Django integration exists today. See [the dependency inventory](PHASE25_INVENTORY.md) and [database documents](../database/README.md).
