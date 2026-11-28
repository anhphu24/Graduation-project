#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test \
    accounts.tests \
    stores.tests \
    catalog.tests \
    catalog.schema_checks \
    recipes.tests \
    recipes.schema_checks \
    coupons.tests \
    coupons.schema_checks \
    coupons.postgres_checks \
    api.tests \
    --verbosity 2
python manage.py spectacular --validate --fail-on-warn --file /dev/null
