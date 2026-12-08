#!/bin/sh
set -eu

mkdir -p "${LOCAL_MEDIA_ROOT:-/app/media}"

python /app/manage.py migrate --noinput
exec python /app/manage.py runserver 0.0.0.0:8000
