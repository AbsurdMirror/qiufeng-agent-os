#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-28088}"
ROUTE="${ROUTE:-/send}"
PROVIDER="${PROVIDER:-litellm}"
MODEL_TYPE="${MODEL_TYPE:-minimax}"
MODEL_NAME="${MODEL_NAME:-}"
API_KEY="${API_KEY:-}"
BASE_URL="${BASE_URL:-}"
MAX_TOKENS="${MAX_TOKENS:-204800}"

cd "$ROOT_DIR"

export PYTHONPATH="$ROOT_DIR"

ARGS=(
  agents/bill_management_agent.py
  --mode http
  --host "$HOST"
  --port "$PORT"
  --route "$ROUTE"
  --provider "$PROVIDER"
  --model-type "$MODEL_TYPE"
  --max-tokens "$MAX_TOKENS"
  --console-log
)

if [[ -n "$MODEL_NAME" ]]; then
  ARGS+=(--model-name "$MODEL_NAME")
fi
if [[ -n "$API_KEY" ]]; then
  ARGS+=(--api-key "$API_KEY")
fi
if [[ -n "$BASE_URL" ]]; then
  ARGS+=(--base-url "$BASE_URL")
fi

exec ./.venv/bin/python "${ARGS[@]}"
