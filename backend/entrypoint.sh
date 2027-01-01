#!/bin/sh
set -e

echo "Collecting Django static files..."

python manage.py collectstatic --noinput

echo "Starting application server..."

exec "$@"
