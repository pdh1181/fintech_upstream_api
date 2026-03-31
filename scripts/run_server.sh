#!/usr/bin/env bash
# scripts/run_server.sh
# ---------------------
# Production startup script for the Upstream API.
# Validates environment, then launches Uvicorn with appropriate worker count.
set -euo pipefail

ENV=${APP_ENV:-dev}
PORT=${PORT:-8000}
WORKERS=${UVICORN_WORKERS:-4}
LOG_LEVEL=${LOG_LEVEL:-info}

echo "========================================="
echo "  FinTech Upstream API"
echo "  ENV:     ${ENV}"
echo "  PORT:    ${PORT}"
echo "  WORKERS: ${WORKERS}"
echo "========================================="

# Sanity-check required env vars
: "${UPSTREAM_API_KEY:?UPSTREAM_API_KEY must be set}"
: "${JWT_SECRET:?JWT_SECRET must be set}"

if [ "$ENV" = "dev" ]; then
    echo "Starting in DEV mode (hot-reload, 1 worker)..."
    exec uvicorn src.api.main:app \
        --host 0.0.0.0 \
        --port "$PORT" \
        --reload \
        --log-level "$LOG_LEVEL"
else
    echo "Starting in PROD mode (${WORKERS} workers)..."
    exec uvicorn src.api.main:app \
        --host 0.0.0.0 \
        --port "$PORT" \
        --workers "$WORKERS" \
        --log-level "$LOG_LEVEL" \
        --access-log \
        --proxy-headers \
        --forwarded-allow-ips="*"
fi
