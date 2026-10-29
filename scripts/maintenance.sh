#!/usr/bin/env bash
# 每项维护独立执行；错误输出到 stdout，避免定时任务因单项失败而报错。
exec 2>&1
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
DATA_DIR="${DATA_DIR:-$REPO_DIR/data}"
DB="$DATA_DIR/dietcal.db"

docker_available() {
  command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1
}

report() {
  echo "--- $1 ---"
  if docker_available; then
    docker system df || echo "提示：无法读取 Docker 空间占用，请检查 Docker 是否运行。"
  else
    echo "提示：Docker 不可用，跳过 Docker 空间统计。"
  fi
  du -sh "$DATA_DIR" || echo "提示：无法读取 data 目录大小：$DATA_DIR"
}

report "清理前"
if docker_available; then
  docker image prune -f --filter until=168h || echo "提示：Docker 镜像清理失败。"
  docker builder prune -f --filter until=168h || echo "提示：Docker 构建缓存清理失败。"
else
  echo "提示：Docker 不可用，跳过镜像和构建缓存清理。"
fi

if [ -f "$DB" ]; then
  size=$(wc -c < "$DB")
  if [ "$size" -gt 52428800 ]; then
    if command -v sqlite3 >/dev/null 2>&1; then
      sqlite3 "$DB" 'VACUUM;' && echo "SQLite VACUUM 完成。" || echo "提示：SQLite VACUUM 失败。"
    else
      echo "提示：未安装 sqlite3，跳过 VACUUM。"
    fi
  else
    echo "数据库不超过 50 MiB，跳过 VACUUM。"
  fi
else
  echo "提示：数据库不存在：$DB"
fi
report "清理后"
exit 0
