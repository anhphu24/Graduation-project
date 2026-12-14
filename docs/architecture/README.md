# Food Rescue architecture

## Current application boundary

Food Rescue has two independent application repositories:

| Application | Responsibility | Current connection |
| --- | --- | --- |
| [React frontend](https://github.com/anhphu24/food-rescue-frontend) | The 10 customer and 7 store management screens, Japanese UI and navigation | Calls Django REST API through the Vite proxy during development |
| [Django backend](https://github.com/anhphu24/Graduation-project) | Session authentication, CSRF, Membership authorization, catalog, recipes, coupons, migrations and Django Admin | PostgreSQL integration database and isolated test database |

The frontend uses React, TypeScript and Vite. Its business operations use versioned Django REST endpoints; browser-only state remains for filters and drafts. See the frontend repository's `docs/SCREEN_MAPPING.md` for routes and screens, [API contract](../API_CONTRACT.md) for implemented operations, and [database documentation](../database/README.md) for the schema.

```text
Customer/store browser -> React frontend -> Django /api/v1/ -> PostgreSQL
Admin browser -> Django /admin/ -> accounts, stores, catalog, recipes, coupons -> PostgreSQL
```

The product flow is product discovery, recipe-based ingredient sets, discount coupons and cashier redemption. Coupon issuance does not create an order or reserve inventory. O-01, O-02 and O-09 are confirmed; the remaining details retain their individual status in [Business Requirements](../BUSINESS_REQUIREMENTS.md). Phase 3.4A proposes [time-based pricing and purchase-confirmed inventory updates](PHASE34A_PRICING_INVENTORY_DESIGN.md); it does not change the running application.

## Backend configuration and deployment

`manage.py`, `config/asgi.py` and `config/wsgi.py` use `config.settings_greenfield`. Its URL configuration, `config.urls_greenfield`, contains Django Admin, the REST API and OpenAPI documentation. Local integration uses a named PostgreSQL database; tests use an isolated database. Standard Django scaffold files, migrations, authentication and authorization remain part of the backend.

There is no approved production deployment path for this separated architecture. PostgreSQL production configuration, backup and rollback, static delivery, and frontend hosting require a separate review before release. Legacy SQLite checkpoint data remain outside both repositories and are not published.

## API and Phase 3.4A design boundary

Current versioned JSON endpoints use `/api/v1/`, session authentication, CSRF and server-side Membership checks. The Phase 3.4A document separates proposed pricing, stock movement and API changes from those implemented endpoints. Do not treat the proposal as a released API or apply its migrations before Project Owner approval.
