#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-18080}"
ROUTE="${ROUTE:-/send}"

cd "$ROOT_DIR"

export PYTHONPATH="$ROOT_DIR"

exec ./.venv/bin/python agents/bill_management_agent.py \
  --mode http \
  --host "$HOST" \
  --port "$PORT" \
  --route "$ROUTE" \
  --console-log
