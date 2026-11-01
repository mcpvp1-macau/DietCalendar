#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.hermes/tools/ffmpeg-9.0.1-darwin-arm64:$PATH"
exec "${WHISPER_PYTHON:-$HOME/.hermes/installs/995e526bebda24d3/environments/3fb9385fb8e44172a28629e6f5275288/venv/bin/python}" -m uvicorn tools.local_whisper_server:app --host 127.0.0.1 --port 8791
