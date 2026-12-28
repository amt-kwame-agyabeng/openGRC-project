#!/usr/bin/env bash
# Lint, tests, then the 70% coverage floor for each app with code.
set -euo pipefail
cd "$(dirname "$0")/.."
ruff check .
python manage.py makemigrations --check --dry-run
pytest
for app in accounts organizations; do
  echo "== $app"
  coverage report --include="$app/*" --fail-under=70
done
