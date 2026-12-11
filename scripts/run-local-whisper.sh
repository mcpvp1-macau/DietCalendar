#!/bin/bash
# 启动本机语音/视频转写服务（local-whisper），监听 127.0.0.1:8791。
# 谁在用：dietcal 容器通过 host.docker.internal:8791 调用，语音和视频共用这一个服务。
# 为什么不在容器里：faster-whisper 装进镜像要 2 GB+，且容器拿不到 Metal。
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.hermes/tools/ffmpeg-9.0.1-darwin-arm64:$PATH"

# 自动挑选一个装了 faster-whisper 的 Python 环境（Hermes 每次重装都会换路径，
# 写死会指向已被删除的 venv，导致 /health 和 /transcribe 全 500）。
pick_python() {
  if [ -n "${WHISPER_PYTHON:-}" ] && [ -x "$WHISPER_PYTHON" ]; then
    echo "$WHISPER_PYTHON"; return 0
  fi
  for py in "$HOME"/.hermes/installs/*/environments/*/venv/bin/python; do
    [ -x "$py" ] || continue
    if "$py" -c 'import faster_whisper, fastapi, uvicorn' >/dev/null 2>&1; then
      echo "$py"; return 0
    fi
  done
  return 1
}

PY="$(pick_python)" || { echo "找不到装了 faster-whisper 的 Python 环境" >&2; exit 1; }
echo "[local-whisper] 使用解释器: $PY"
exec "$PY" -m uvicorn tools.local-whisper-server:app --host 127.0.0.1 --port 8791
