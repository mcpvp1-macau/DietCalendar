#!/usr/bin/env bash
set -euo pipefail

TAILSCALE_APP="/Applications/Tailscale.app/Contents/MacOS/Tailscale"
if [ -x "$TAILSCALE_APP" ]; then
  TAILSCALE="$TAILSCALE_APP"
elif command -v tailscale >/dev/null 2>&1; then
  TAILSCALE="$(command -v tailscale)"
else
  echo "错误：找不到 Tailscale.app 或 tailscale 命令。" >&2
  exit 1
fi

HTTPS_PORT="${HTTPS_PORT:-8444}"
LOCAL_PORT="${LOCAL_PORT:-8790}"
status="$($TAILSCALE serve status 2>&1 || true)"
if printf '%s\n' "$status" | grep -Eq "(^|[^0-9])${HTTPS_PORT}([^0-9]|$)"; then
  "$TAILSCALE" serve --https="$HTTPS_PORT" off
fi

"$TAILSCALE" serve --bg --https="$HTTPS_PORT" "http://127.0.0.1:$LOCAL_PORT"
echo "Tailscale Serve 已设置：https $HTTPS_PORT → http://127.0.0.1:$LOCAL_PORT"
"$TAILSCALE" serve status
