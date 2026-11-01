#!/bin/bash
# 启动本机语音/视频转写服务（local-whisper），监听 127.0.0.1:8791。
# 谁在用：dietcal 容器通过 host.docker.internal:8791 调用，语音和视频共用这一个服务。
# 为什么不在容器里：faster-whisper 装进镜像要 2 GB+，且容器拿不到 Metal。
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.hermes/tools/ffmpeg-9.0.1-darwin-arm64:$PATH"
exec "${WHISPER_PYTHON:-$HOME/.hermes/installs/995e526bebda24d3/environments/3fb9385fb8e44172a28629e6f5275288/venv/bin/python}" \
  -m uvicorn tools.local-whisper-server:app --host 127.0.0.1 --port 8791
