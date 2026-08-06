#!/bin/sh
# Entrypoint for the Docker container. Reads env vars (injected by the platform)
# and starts the bot.
set -e
cd /app

echo "Starting Premium Session Bot…"
echo "API_ID set: $([ -n "$API_ID" ] && echo yes || echo NO)"
echo "BOT_TOKEN set: $([ -n "$BOT_TOKEN" ] && echo yes || echo NO)"
echo "MONGO_URI set: $([ -n "$MONGO_URI" ] && echo yes || echo NO)"

exec python -u main.py
