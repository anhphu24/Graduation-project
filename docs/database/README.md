# Food Rescue PostgreSQL schema

This directory documents the implemented Django schema: `accounts`, `stores`, `catalog`, `recipes`, and `coupons` plus Django's auth/Admin tables. The canonical `config.settings_greenfield` installs these apps and targets only the exact local PostgreSQL development database. It contains no reservation/order model or inventory-hold workflow. React remains a mock client and no REST API exists yet.

Read [SCHEMA.md](SCHEMA.md), [ERD.md](ERD.md), [RELATIONSHIPS.md](RELATIONSHIPS.md), [DATA_DICTIONARY.md](DATA_DICTIONARY.md), [CONSTRAINTS.md](CONSTRAINTS.md), [MIGRATION_PLAN.md](MIGRATION_PLAN.md), and [CHANGELOG.md](CHANGELOG.md). All eight documents describe the same greenfield model.

## Local development/test databases

Create two local PostgreSQL databases, owned by `food_rescue_dev`: `food_rescue_phase2_dev` and `test_food_rescue_phase2_dev`. Grant the role `CREATE` on the `public` schema. The settings guard accepts only the exact development database name, loopback host and port 5432. The test runner uses the fixed dedicated test database. Never point these settings at production.

Keep the password outside the repository in `%APPDATA%\postgresql\pgpass.conf` with lines for both database names, `localhost:5432:<database>:food_rescue_dev:<password>`. Limit read access to the current Windows account. Do not paste the password into chat or source. libpq reads the passfile when the Django password setting is empty.

```powershell
python -m pip install -r requirements.txt
$env:FOOD_RESCUE_DB_TARGET = 'phase2_dev'
$env:FOOD_RESCUE_PG_NAME = 'food_rescue_phase2_dev'
$env:FOOD_RESCUE_PG_HOST = 'localhost'
$env:FOOD_RESCUE_PG_PORT = '5432'
$env:FOOD_RESCUE_PG_USER = 'food_rescue_dev'
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --plan
python manage.py test accounts.tests catalog.schema_checks recipes.schema_checks coupons.schema_checks coupons.postgres_checks --keepdb
```

For a **fresh, empty** isolated development database, run `python scripts/verify_phase2_database.py`, `python manage.py migrate`, then `python manage.py seed_phase2`. The verifier intentionally rejects an already migrated database; do not rerun it on the existing development database. The seed command also verifies engine, host, name and settings module before writing fictional data.

## Verified history (2026-11-24)

- The local development and dedicated test databases passed pre-migration owner, emptiness, loopback and schema-write checks. Greenfield migrations ran successfully; the seed readback matched 1 chain, 2 branches, 3 products, 6 lots, 1 recipe, 1 set and 1 coupon template.
- The original 13 PostgreSQL regression tests passed, including same-key and distinct-key concurrent coupon redemption. After account-service decoupling, 12 additional auth/profile/Membership tests passed in the 25-test focused PostgreSQL run.
- `db.sqlite3` was never a migration target. The obsolete workspace file was removed after a matching local checkpoint copy was verified. Current development commands default to `config.settings_greenfield`. Production deployment and rollback still require a separate PostgreSQL plan.
