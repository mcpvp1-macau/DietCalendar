#!/usr/bin/env bash
# 每项维护独立执行；错误输出到 stdout，避免定时任务因单项失败而报错。
exec 2>&1
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
DATA_DIR="${DATA_DIR:-$HOME/Documents/DietCalendar/data}"
DB="$DATA_DIR/dietcal.db"

docker_available() {
  command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1
}

check_docker_usage() {
  local df_output total_bytes

  df_output=$(docker system df --format '{{.Type}}\t{{.Size}}' 2>/dev/null) || {
    echo "提示：无法读取 Docker 空间占用，请检查 Docker 是否运行。"
    return
  }

  total_bytes=$(printf '%s\n' "$df_output" | awk -F '\t' '
    function bytes(value, number, unit) {
      number = value
      sub(/[A-Za-z]+$/, "", number)
      unit = value
      sub(/^[0-9.]+/, "", unit)
      if (unit == "B")   return number
      if (unit == "kB" || unit == "KB" || unit == "KiB") return number * 1024
      if (unit == "MB" || unit == "MiB") return number * 1024 * 1024
      if (unit == "GB" || unit == "GiB") return number * 1024 * 1024 * 1024
      if (unit == "TB" || unit == "TiB") return number * 1024 * 1024 * 1024 * 1024
      return 0
    }
    $1 == "Images" || $1 == "Build Cache" { total += bytes($2) }
    END { printf "%.0f\n", total }
  ')

  if [ -n "$total_bytes" ] && [ "$total_bytes" -gt $((3 * 1024 * 1024 * 1024)) ]; then
    awk -v bytes="$total_bytes" 'BEGIN { printf "⚠️ Docker 占用 %.2f GB，超过 3 GB 上限\n", bytes / 1024 / 1024 / 1024 }'
  fi
}

check_data_usage() {
  local data_kb

  if [ ! -d "$DATA_DIR" ]; then
    echo "提示：无法读取 data 目录大小：$DATA_DIR"
    return
  fi

  data_kb=$(du -sk "$DATA_DIR" 2>/dev/null | awk 'NR == 1 { print $1 }')
  if [ -z "$data_kb" ]; then
    echo "提示：无法读取 data 目录大小：$DATA_DIR"
  elif [ "$data_kb" -gt $((3 * 1024 * 1024)) ]; then
    awk -v kb="$data_kb" 'BEGIN { printf "⚠️ 数据目录 %.2f GB（照片增长偏快）\n", kb / 1024 / 1024 }'
  fi
}

if docker_available; then
  docker image prune -f --filter until=168h >/dev/null 2>&1 || echo "提示：Docker 镜像清理失败。"
  docker builder prune -f --keep-storage 2GB >/dev/null 2>&1 || echo "提示：Docker 构建缓存清理失败。"
  check_docker_usage
else
  echo "提示：Docker 不可用，跳过镜像和构建缓存清理。"
fi

if [ -f "$DB" ]; then
  size=$(wc -c < "$DB")
  if [ "$size" -gt 52428800 ] && command -v sqlite3 >/dev/null 2>&1; then
    sqlite3 "$DB" 'VACUUM;' >/dev/null 2>&1 || echo "提示：SQLite VACUUM 失败。"
  elif [ "$size" -gt 52428800 ]; then
    echo "提示：未安装 sqlite3，跳过 VACUUM。"
  fi
else
  echo "提示：数据库不存在：$DB"
fi

check_data_usage
exit 0
