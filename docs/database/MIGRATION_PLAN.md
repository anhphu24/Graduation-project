# Greenfield PostgreSQL migration plan and evidence

The Project Owner approved a fresh PostgreSQL schema and cancelled migration of legacy SQLite reservation data. The canonical app graph contains Django auth/Admin, accounts, stores, catalog, recipes and coupons. The initial new-app migrations are `catalog/0001_initial.py`, `recipes/0001_initial.py` and `coupons/0001_initial.py`; existing accounts/stores migrations are reused. No migration dependency points to products, reservations or market.

For a **new empty local** `food_rescue_phase2_dev` database, verify loopback address, ownership, emptiness and schema permissions with `scripts/verify_phase2_database.py`; inspect `python manage.py migrate --plan`; apply migrations; run `seed_phase2`; then run the focused PostgreSQL tests against the fixed separate test database. These steps were completed on 2026-11-24. The seed counts matched readback and all 13 original PostgreSQL tests, including two concurrency cases, passed. The existing development database is already migrated and seeded; do not treat the empty-database verifier as a repeatable health check.

No legacy business data is copied into PostgreSQL. The obsolete local SQLite file was removed after an identical checkpoint copy was verified; no production database or backup was touched. Production deployment and PostgreSQL rollback are a separate phase.

## Phase 3.4B additive change

Migration files: `catalog/0003_stockmovement.py`, `stores/0003_timesalewindow_discount_kind_and_more.py`, and `coupons/0004_redemptionitem_base_sale_price_snapshot_and_more.py`. Their dependency graph is additive and does not remove an existing table or column.

The repository adds nullable per-lot TimeSaleWindow configuration fields and nullable checkout snapshots for existing RedemptionItem rows, plus a new StockMovement audit table. The migration must not synthesize discount schedules, historical purchase lots, stock deductions or movement records. Existing StoreLot quantities, coupon issuance terms and redemption history remain intact. New cashier confirmations populate the actual-lot and price snapshots and deduct only confirmed purchased quantities.

Apply and verify the migration first on the isolated PostgreSQL test database through Django's test runner and migration checks. Deployment order for a separately approved persistent database is: inspect migration plan and backup policy, apply additive migration, start the updated backend, verify old P6 and X2 compatibility, then migrate React to the new time-sale/adjustment/actual-lot interfaces. The persistent `food_rescue_integration_dev`, `food_rescue_phase2_dev` and production databases must not be migrated under Phase 3.4B authorization.

Rollback of application behavior may use the previous backend version while retaining additive columns and StockMovement records, but X2 redemption and P6/P7 quantity writes must be disabled until a stock-aware version is restored. Do not run a destructive reverse migration after purchases or adjustments have been recorded; reconcile lot balances and movement history before any later schema rollback. No historical redemption is retroactively deducted.
