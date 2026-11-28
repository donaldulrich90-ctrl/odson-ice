#!/bin/sh
set -e
mkdir -p "$DATA_DIR" "$MEDIA_ROOT"
python manage.py migrate --noinput
exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers ${GUNICORN_WORKERS:-3} --access-logfile -
