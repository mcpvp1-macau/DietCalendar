#!/bin/bash
# DietCalendar 手动启动脚本（排障 / 不用重启机器时用）。
# 开机自启不走这里：launchd 执行的是
#   ~/Library/Application Support/DietCalendar/autostart-runner.sh
# 两者是同一份逻辑的副本，改的时候要同步。
set -uo pipefail
export PATH="/usr/local/bin:/opt/homebrew/bin:$HOME/.docker/bin:/usr/bin:/bin"

REPO="$HOME/Documents/AGENT/CODEX/DietCalendar"
HIGH="$HOME/Library/Application Support/DietCalendar"
log() { printf '[%s] %s\n' "$(date '+%F %T')" "$*"; }

# 1. 等 Docker Desktop 守护进程可用（最长 5 分钟）
for i in $(seq 1 60); do
  if docker info >/dev/null 2>&1; then log "docker ready after ${i}x5s"; break; fi
  sleep 5
done
if ! docker info >/dev/null 2>&1; then log "docker never became ready, abort"; exit 1; fi

# 2. 拉起应用容器（restart: unless-stopped 下 up -d 是幂等的）
log "starting dietcal container"
docker compose -f "$REPO/docker-compose.yml" up -d 2>&1 | tail -3

# 3. 拉起转写服务。开机场景必须用 Application Support 里的副本：
#    launchd 执行 ~/Documents 下的脚本会被 TCC 拒绝。
if curl -fsS -m 3 http://127.0.0.1:8791/health >/dev/null 2>&1; then
  log "local-whisper already listening, skip"
else
  log "starting local-whisper"
  nohup /bin/bash "$HIGH/run-local-whisper.sh" >>/tmp/dietcal-whisper.log 2>&1 &
fi

# 4. 等两者就绪再退出，保证日志里能看到结果
for i in $(seq 1 30); do
  app=$(curl -fsS -m 2 -o /dev/null -w '%{http_code}' http://127.0.0.1:8790/healthz 2>/dev/null || true)
  stt=$(curl -fsS -m 2 http://127.0.0.1:8791/health 2>/dev/null | head -c 24 || true)
  if [ "$app" = "200" ] && [ -n "$stt" ]; then
    log "ready: app=200 stt=$stt"
    exit 0
  fi
  sleep 5
done
log "started but not yet ready (app=$app stt=$stt)"
exit 0
