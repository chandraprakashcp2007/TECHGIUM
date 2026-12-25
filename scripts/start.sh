#!/bin/sh
# Start HEALTHHALO on this computer: sh scripts/start.sh [port]
cd "$(dirname "$0")/.." || exit 1
if [ -f .env ]; then
  set -a
  . ./.env
  set +a
fi
exec uv run python -m healthhalo serve --port "${1:-8765}"
