#!/bin/sh
set -e

# Railway: API + worker in one container (see start-railway.sh).
if [ "${RUN_ALL_IN_ONE:-0}" = "1" ]; then
  exec bash ./start-railway.sh
fi

# Migrations and seed only for the API container (RUN_MIGRATIONS=1),
# the worker starts straight away.
if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
  echo "applying migrations…"
  alembic upgrade head
  python scripts/seed.py
fi

exec "$@"
