#!/bin/sh
set -e

echo "[Entrypoint] Starting Enterprise Document Intelligence Platform backend..."

# Wait for database and apply schema and baseline seeds
echo "[Entrypoint] Running database migrations and idempotent baseline seeds..."
python -m app.database.init_db

echo "[Entrypoint] Database ready. Starting application server..."
exec "$@"
