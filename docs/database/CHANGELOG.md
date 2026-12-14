# Database architecture changelog

## 2026-11-24 — PostgreSQL greenfield

- The Project Owner approved a fresh PostgreSQL business schema instead of adding to the legacy reservation database.
- Implemented catalog, recipes and coupons migrations and service rules while reusing accounts/stores models and migrations.
- Applied migrations to the isolated local development database and seeded fictional data. Readback matched the documented counts.
- Passed 13 focused PostgreSQL tests, including two concurrent coupon redemption cases. No legacy SQLite or production database migration occurred.

## 2026-11-24 — Phase 2.5 source consolidation

- Made `config.settings_greenfield` self-contained and the default for development, WSGI and ASGI. It accepts only the exact local PostgreSQL development/test targets.
- Removed the account service dependency on legacy `reservations.Order` and added 12 PostgreSQL-safe auth/profile/Membership tests; the combined 25-test suite passed.
- Kept the implemented schema and all eight database documents. Legacy source removal and production deployment remain separately tracked in the architecture inventory.

## 2026-11-25 — Authorized legacy retirement

- Verified that the PostgreSQL migration graph has no legacy app nodes or dependencies, then removed the obsolete reservation/product/market/core modules and their migrations. No greenfield migration or PostgreSQL schema was changed.
- Removed the root SQLite file only after its SHA-256 matched an integrity-checked local checkpoint copy. No legacy data was imported and no production database or backup was touched.
- Retired the SQLite deployment source and workflow. Production deployment for the new architecture remains unconfigured and requires a separate PostgreSQL cutover plan.
- Re-ran the complete 25-test PostgreSQL suite, including concurrent coupon redemption, and confirmed no migration drift or unapplied migrations.

## 2026-12-15 — Phase 3.4B backend pricing and stock transaction

- Added per-lot Japan-time discount schedule fields, actual purchased-lot and checkout-price snapshots, and a StockMovement audit model through additive migrations.
- Confirmed purchases deduct actual purchased quantities only once in the coupon redemption transaction. Recipe-set and coupon acquisition still do not reserve or deduct stock.
- Historical redemptions and current application database records are not backfilled or modified. The new migration is verified on a dedicated PostgreSQL test database; persistent database application requires separate authorization.
