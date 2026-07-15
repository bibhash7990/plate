#!/bin/sh
set -e

# Apply schema, then load seed data (seed_meals is idempotent), then serve.
python manage.py migrate --noinput
python manage.py seed_meals

# Bind the platform-provided $PORT when present (Render), else 8000 (compose).
exec gunicorn config.wsgi:application \
    --bind "0.0.0.0:${PORT:-8000}" \
    --workers 3 \
    --access-logfile - \
    --error-logfile -
