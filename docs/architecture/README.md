# Food Rescue architecture

## Current development boundary

Food Rescue has two independent application repositories:

| Application | Responsibility | Current connection |
| --- | --- | --- |
| [React frontend](https://github.com/anhphu24/food-rescue-frontend) | The 10 customer and 7 store management screens, Japanese UI, navigation, and browser-local demo state | No backend API calls yet |
| [Django backend](https://github.com/anhphu24/Graduation-project) | Authentication, store Membership authorization, catalog, recipes, coupons, migrations, and Django Admin | Local PostgreSQL for Admin and backend tests |

The frontend uses React, TypeScript, and Vite. Its mock data and interactions do not access Django or PostgreSQL. The backend exposes only `/admin/`; no REST endpoint or browser-to-database customer flow is implemented. See the frontend repository's `docs/SCREEN_MAPPING.md` for routes and screens, and [database documentation](../database/README.md) for the implemented schema.

```text
Customer/store browser -> React frontend -> browser-local demo state
Admin browser -> Django /admin/ -> accounts, stores, catalog, recipes, coupons -> PostgreSQL
```

The confirmed product direction is product discovery, recipe-based ingredient sets, discount coupons, and cashier redemption. Current behavior is a provisional MVP baseline. Coupon issuance does not create an order or reserve inventory. Business decisions O-01–O-11 remain deferred in [Business Requirements](../BUSINESS_REQUIREMENTS.md); mock behavior is not an approved production rule.

## Backend configuration and deployment

`manage.py`, `config/asgi.py`, and `config/wsgi.py` use `config.settings_greenfield`. Its URL configuration, `config.urls_greenfield`, contains Django Admin only. Development settings accept only the named loopback PostgreSQL database and a separate fixed test database. Standard Django scaffold files, migrations, authentication, and authorization remain part of the backend.

There is no approved production deployment path for this separated architecture. PostgreSQL production configuration, backup and rollback, static delivery, and frontend hosting require a separate review before release. Legacy SQLite checkpoint data remain outside both repositories and are not published.

## Phase 3 interface

Design versioned JSON endpoints under `/api/` before implementing them. The contract must define authentication and CSRF behavior, server-side Membership checks, validation, loading/empty/error/success responses, and data freshness for coupon, inventory, pricing, and cashier verification. The frontend and backend must then be tested together; passing separate frontend and Django tests does not establish an end-to-end flow.
