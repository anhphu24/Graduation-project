# Food Rescue Backend

Food Rescue is a food-waste reduction project centered on discovering products, assembling recipe-based ingredient sets, and using discount coupons at checkout. This repository contains the independent Django/PostgreSQL backend. The [React frontend](https://github.com/anhphu24/food-rescue-frontend) is a separate repository and currently runs with mock data; no frontend-to-backend REST integration exists yet.

The current domain implementation is a provisional MVP baseline. The 11 open business decisions (O-01–O-11) remain deferred in [Business Requirements](docs/BUSINESS_REQUIREMENTS.md). Demo behavior must not be interpreted as approved production policy.

## Architecture and stack

Django models, services, permissions, and management commands use PostgreSQL. Django Admin is the only HTTP interface currently configured at `/admin/`; REST API and Swagger/OpenAPI documentation are planned, not implemented. Authentication, store Membership authorization, data integrity, and coupon reuse protection remain backend responsibilities.

Issuing a coupon does not create an order or reserve stock. Django Admin and backend tests use local PostgreSQL; the React demo runs independently with browser-local data.

| Technology | Version or constraint |
| --- | --- |
| Python | 3.13.3 in the verified local environment |
| Django | 5.2.19, pinned in `requirements.txt` |
| PostgreSQL | 19.0 in the verified local environment; CI uses PostgreSQL 16 |
| psycopg | 3.3.9 installed locally; `>=3.2,<4` in `requirements.txt` |
| django-anymail | 15.2, pinned in `requirements.txt` |

## Repository structure

```text
accounts/             User profiles, authentication services, and account tests
stores/               Chains, branches, Membership, and store permissions
catalog/              Products and store inventory lots
recipes/              Recipes and ingredient sets
coupons/              Coupon templates, issuance, redemption, and checks
config/               Django settings, Admin URLs, ASGI/WSGI
docs/                 Business requirements, architecture, and database design
scripts/              Database verification and CI helpers
.github/workflows/     Backend CI and smoke-check configuration
manage.py              Django command entry point
requirements.txt       Python dependencies
.env.example           Development environment variable examples
```

Each of the five applications retains its standard Django scaffold files and migration history. The implemented schema is described in [database documentation](docs/database/README.md), with the repository boundary in [architecture documentation](docs/architecture/README.md).

## Local setup on Windows PowerShell

Install Python and PostgreSQL, then create the isolated local development and test databases and role described in [database setup](docs/database/README.md). Run these commands from this repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:FOOD_RESCUE_DB_TARGET = 'phase2_dev'
$env:FOOD_RESCUE_PG_NAME = 'food_rescue_phase2_dev'
$env:FOOD_RESCUE_PG_HOST = 'localhost'
$env:FOOD_RESCUE_PG_PORT = '5432'
$env:FOOD_RESCUE_PG_USER = 'food_rescue_dev'
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py runserver
```

The development server listens at `http://127.0.0.1:8000/`; the configured Django Admin page is `http://127.0.0.1:8000/admin/`. A superuser account is required to sign in. For a fresh isolated database, create one with `.\.venv\Scripts\python.exe manage.py createsuperuser` after migration.

`manage.py` uses `config.settings_greenfield` and `config.urls_greenfield`. The settings guard accepts only the named loopback development database on port 5432; tests use `test_food_rescue_phase2_dev`. Set `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, and `DJANGO_ALLOWED_HOSTS` appropriately for a local session. See [`.env.example`](.env.example) for names and safe placeholders. Django does **not** load that file automatically. Keep the PostgreSQL password in a user-local `%APPDATA%\postgresql\pgpass.conf` or a temporary environment variable; never commit real credentials or data.

For a **new, empty isolated database only**, verify it, apply migrations, and load fictional seed data:

```powershell
.\.venv\Scripts\python.exe scripts/verify_phase2_database.py
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_phase2
```

Do not run the empty-database verifier or seed command against an existing populated database. Existing application records must be preserved.

## Backend verification

Use the same environment variables shown above. The test command targets the dedicated PostgreSQL test database and runs the existing 25 regression tests:

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py migrate --check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test accounts.tests catalog.schema_checks recipes.schema_checks coupons.schema_checks coupons.postgres_checks --keepdb
```

CI runs the backend checks with PostgreSQL 16. No migration or test command should be pointed at production data.

## Workspace and next phase

To open both repositories in VS Code, choose **File → Open Workspace from File** and select `../Food-Rescue.code-workspace` from this repository. The workspace contains the backend and frontend as separate Git repositories.

The [Phase 3.0 API contract](docs/API_CONTRACT.md) is a design draft. Phase 3.1 will implement reviewed REST endpoints and Swagger/OpenAPI documentation, then connect the frontend. Production database deployment, backup, and rollback require their own reviewed plan. Business rules that remain unresolved are tracked in [Business Requirements](docs/BUSINESS_REQUIREMENTS.md).
