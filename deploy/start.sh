#!/bin/sh
set -e

# Render supplies postgres://... ; the app needs the psycopg driver name.
case "$DATABASE_URL" in
  postgres://*) DATABASE_URL="postgresql+psycopg://${DATABASE_URL#postgres://}" ;;
  postgresql://*) DATABASE_URL="postgresql+psycopg://${DATABASE_URL#postgresql://}" ;;
esac
export DATABASE_URL

export PORT="${PORT:-10000}"
envsubst '${PORT}' < /etc/nginx/nginx.conf.template > /etc/nginx/nginx.conf

# Open the public port first so the host sees the service while migrations run.
nginx -c /etc/nginx/nginx.conf

cd /app
runuser -u appuser -- alembic upgrade head
exec runuser -u appuser -- uvicorn app.main:app \
  --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips '*'