#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
exec "${WHISPER_PYTHON:-python3}" -m uvicorn tools.stt_server:app --host "${STT_HOST:-0.0.0.0}" --port 8791
