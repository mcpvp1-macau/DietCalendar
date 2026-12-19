#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

export DATA_DIR="${DATA_DIR:-$HOME/Documents/DietCalendar/dev-data}"
export STT_URL="${STT_URL:-http://127.0.0.1:8791}"
mkdir -p "$DATA_DIR"

exec python -m uvicorn app.main:app --host 127.0.0.1 --port "${DEV_PORT:-8790}" --reload
