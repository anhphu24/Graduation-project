#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

# CI uses the disposable PostgreSQL service declared in .github/workflows/ci.yml.
# Never make live AI or search requests during regression tests.
export FOOD_RESCUE_AI_PROVIDER=
export FOOD_RESCUE_SEARCH_PROVIDER=
export GEMINI_API_KEY=
export TAVILY_API_KEY=

python -m unittest scripts.test_verify_local
python manage.py check
python manage.py makemigrations --check --dry-run
python scripts/ci_tests.py
python manage.py spectacular --validate --fail-on-warn --file /dev/null
