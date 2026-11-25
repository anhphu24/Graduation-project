#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test \
    accounts.tests \
    catalog.schema_checks \
    recipes.schema_checks \
    coupons.schema_checks \
    coupons.postgres_checks \
    --verbosity 2
