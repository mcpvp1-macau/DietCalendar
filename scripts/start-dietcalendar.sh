#!/bin/bash
# 手动启动全栈（排障用）。开机自启走 ~/Library/Application Support/DietCalendar/autostart-runner.sh，
# 两份逻辑一致，改动要同步。
set -uo pipefail
export PATH="/usr/local/bin:/opt/homebrew/bin:$HOME/.docker/bin:/usr/bin:/bin"

REPO="$HOME/Documents/DietCalendar/app"
HIGH="$HOME/Library/Application Support/DietCalendar"
log() { printf '[%s] %s\n' "$(date '+%F %T')" "$*"; }

for i in $(seq 1 60); do
  if docker info >/dev/null 2>&1; then log "docker ready (${i}x5s)"; break; fi
  sleep 5
done
docker info >/dev/null 2>&1 || { log "docker not ready, abort"; exit 1; }

log "starting dietcal container"
docker compose -f "$REPO/docker-compose.yml" up -d 2>&1 | tail -2

if curl -fsS -m 3 http://127.0.0.1:8791/health >/dev/null 2>&1; then
  log "local-whisper already listening"
  exit 0
fi
log "starting local-whisper in foreground (Ctrl-C to stop)"
exec /bin/bash "$HIGH/run-local-whisper.sh"
