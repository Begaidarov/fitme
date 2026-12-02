#!/bin/bash
# Railway: API and arq worker share one service, because a Railway volume
# (the uploads) can be attached to a single service only.
# If either process exits, the container exits and Railway restarts it.
set -e

alembic upgrade head
python scripts/seed.py

arq app.workers.settings.WorkerSettings &
uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" \
  --proxy-headers --forwarded-allow-ips "*" &

wait -n
exit 1
