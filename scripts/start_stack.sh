#!/usr/bin/env bash
# 开机自启：等待 Docker 就绪 → 拉起 dietcal 容器 → 拉起 local-whisper 转写服务。
# 由 launchd（local.dietcal.stack）在登录时调用。
set -uo pipefail
export PATH="/usr/local/bin:/opt/homebrew/bin:$HOME/.docker/bin:/usr/bin:/bin"

REPO="$HOME/Documents/AGENT/CODEX/DietCalendar"
COMPOSE="docker compose -f $REPO/docker-compose.yml"
log() { printf '[%s] %s\n' "$(date '+%F %T')" "$*"; }

# 1. 等 Docker Desktop 守护进程可用（最长 5 分钟）
for i in $(seq 1 60); do
  if docker info >/dev/null 2>&1; then log "docker ready after ${i}x5s"; break; fi
  log "waiting for docker ($i/60)"
  sleep 5
done
if ! docker info >/dev/null 2>&1; then log "docker never became ready, abort"; exit 1; fi

# 2. 拉起应用容器（restart: unless-stopped 下 up -d 是幂等的）
log "starting dietcal container"
$COMPOSE up -d 2>&1 | tail -3

# 3. 拉起转写服务（如果 launchd 已经托管就不再起第二个）
if launchctl print "gui/$(id -u)/local.dietcal.whisper" >/dev/null 2>&1; then
  log "whisper managed by launchd, skip"
else
  if curl -fsS -m 3 http://127.0.0.1:8791/health >/dev/null 2>&1; then
    log "whisper already listening, skip"
  else
    log "starting local-whisper"
    nohup "$REPO/scripts/whisper_serve.sh" >>/tmp/dietcal-whisper.log 2>&1 &
  fi
fi

# 4. 等两者就绪再退出，保证日志里能看到结果
for i in $(seq 1 30); do
  app=$(curl -fsS -m 2 -o /dev/null -w '%{http_code}' http://127.0.0.1:8790/healthz 2>/dev/null || true)
  stt=$(curl -fsS -m 2 http://127.0.0.1:8791/health 2>/dev/null | head -c 20 || true)
  if [ "$app" = "200" ] && [ -n "$stt" ]; then
    log "ready: app=200 stt=$stt"
    exit 0
  fi
  sleep 5
done
log "started but not yet ready (app=$app stt=$stt)"
exit 0
