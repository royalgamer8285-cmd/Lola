#!/bin/sh
# Entrypoint for Render web service (Docker).
set -e
cd /app

echo "Starting Premium Session Bot on Render (web service)…"
echo "PORT=$PORT"
echo "API_ID set: $([ -n "$API_ID" ] && echo yes || echo NO)"
echo "BOT_TOKEN set: $([ -n "$BOT_TOKEN" ] && echo yes || echo NO)"
echo "KEEPALIVE_URL set: $([ -n "$KEEPALIVE_URL" ] && echo yes || echo NO)"

exec python -u main.py
