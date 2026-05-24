#!/usr/bin/env sh
set -eu

if [ "${MYCIS_INIT_DB_ON_START:-false}" = "true" ]; then
  python scripts/init_db.py
fi

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
