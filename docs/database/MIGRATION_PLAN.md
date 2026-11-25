# Greenfield PostgreSQL migration plan and evidence

The Project Owner approved a fresh PostgreSQL schema and cancelled migration of legacy SQLite reservation data. The canonical app graph contains Django auth/Admin, accounts, stores, catalog, recipes and coupons. The initial new-app migrations are `catalog/0001_initial.py`, `recipes/0001_initial.py` and `coupons/0001_initial.py`; existing accounts/stores migrations are reused. No migration dependency points to products, reservations or market.

For a **new empty local** `food_rescue_phase2_dev` database, verify loopback address, ownership, emptiness and schema permissions with `scripts/verify_phase2_database.py`; inspect `python manage.py migrate --plan`; apply migrations; run `seed_phase2`; then run the focused PostgreSQL tests against the fixed separate test database. These steps were completed on 2026-11-24. The seed counts matched readback and all 13 original PostgreSQL tests, including two concurrency cases, passed. The existing development database is already migrated and seeded; do not treat the empty-database verifier as a repeatable health check.

No legacy business data is copied into PostgreSQL. The obsolete local SQLite file was removed after an identical checkpoint copy was verified; no production database or backup was touched. Production deployment and PostgreSQL rollback are a separate phase.
