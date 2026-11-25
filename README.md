# Food Rescue backend

Django 5.2 and PostgreSQL backend for the Food Rescue MVP. The independent Japanese React frontend is [food-rescue-frontend](https://github.com/anhphu24/food-rescue-frontend). This backend currently exposes Django Admin at `/admin/`; REST APIs and React integration are Phase 3 work.

The confirmed product direction is product discovery → recipe → ingredient set → coupon → cashier redemption. Coupon acquisition does not reserve stock. Current backend behavior is a provisional MVP baseline. The 11 business decisions O-01–O-11 remain **DEFERRED**, as recorded in [BUSINESS_REQUIREMENTS.md](docs/BUSINESS_REQUIREMENTS.md); mock behavior is not an approved production policy. Authentication, Membership authorization, data integrity and protection against coupon reuse remain required.

## Run locally (PowerShell)

Use Python 3.13 and PostgreSQL 16. Create the isolated local database and user as described in [database setup](docs/database/README.md). Keep the database password in the user-local PostgreSQL passfile or environment, never in Git. From this repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:FOOD_RESCUE_DB_TARGET = 'phase2_dev'
$env:FOOD_RESCUE_PG_NAME = 'food_rescue_phase2_dev'
$env:FOOD_RESCUE_PG_USER = 'food_rescue_dev'
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py runserver
```

`manage.py` uses `config.settings_greenfield`. Its guard accepts only the named loopback development database on port 5432 and the separate test database `test_food_rescue_phase2_dev`. For a **new empty isolated database only**, run `python manage.py migrate` and then `python manage.py seed_phase2`. Do not reseed an existing database.

## Verify

```powershell
$env:FOOD_RESCUE_DB_TARGET = 'phase2_dev'
$env:FOOD_RESCUE_PG_NAME = 'food_rescue_phase2_dev'
$env:FOOD_RESCUE_PG_USER = 'food_rescue_dev'
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py showmigrations
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test accounts.tests catalog.schema_checks recipes.schema_checks coupons.schema_checks coupons.postgres_checks --keepdb
```

The test command uses the dedicated PostgreSQL test database. `scripts/run_ci.sh` runs the same backend checks in CI. `scripts/verify_phase2_database.py` is for an **empty** database preflight; it deliberately rejects a seeded development database.

## Source and boundaries

- `accounts/`, `stores/`: authentication, profiles, chain/branch Membership and Admin.
- `catalog/`, `recipes/`, `coupons/`: domain models, migrations, services and regression tests.
- `config/`: guarded development settings, Admin URLs, WSGI and ASGI.
- `docs/database/`, `docs/architecture/`: current database documents and historical migration records.
- `.github/workflows/ci.yml`: PostgreSQL-backed CI. The separate `ssh-smoke.yml` is read only; it is not a deployment pipeline.

The retired SQLite deployment path is not supported. Production PostgreSQL configuration, backup and rollback still require design and approval. Legacy SQLite checkpoints with account data remain only in the original local baseline checkout, outside both Git repositories; do not publish or delete them. The separated source derives from local Phase 2.7 baseline `14fac60ed892755a602606edb591918c40cd3264`. No remote push has been made.
