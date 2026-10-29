#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
DATA_DIR="${DATA_DIR:-$REPO_DIR/data}"
BACKUP_DIR="${BACKUP_DIR:-${HOME:?HOME 未设置}/Documents/饮食备份}"
DB="$DATA_DIR/dietcal.db"

if ! command -v sqlite3 >/dev/null 2>&1; then
  echo "错误：找不到 sqlite3，请先安装 sqlite3 后再运行备份。" >&2
  exit 1
fi
if ! command -v rsync >/dev/null 2>&1; then
  echo "错误：找不到 rsync，无法备份照片。" >&2
  exit 1
fi
if [ ! -f "$DB" ]; then
  echo "错误：数据库不存在：$DB" >&2
  exit 1
fi

mkdir -p "$BACKUP_DIR" "$DATA_DIR/photos" "$BACKUP_DIR/photos"
TODAY="$(date +%Y%m%d)"
BACKUP_DB="$BACKUP_DIR/db-$TODAY.db"
SQL_BACKUP_DB="${BACKUP_DB//\'/\'\'}"

sqlite3 "$DB" ".backup '$SQL_BACKUP_DB'"
rsync -a --delete "$DATA_DIR/photos/" "$BACKUP_DIR/photos/"

# 保留最近 14 份，并额外保留最近 6 个自然月中每月最新的一份。
KEEP_LIST="$(mktemp -t dietcal-keep.XXXXXX)"
cleanup() { rm -f "$KEEP_LIST"; }
trap cleanup EXIT

printf '%s\n' "$BACKUP_DIR"/db-????????.db | sort -r | sed -n '1,14p' | while IFS= read -r path; do
  [ -f "$path" ] || continue
  basename "$path" >> "$KEEP_LIST"
done
for months_ago in 0 1 2 3 4 5; do
  month_key="$(date -v-${months_ago}m +%Y%m)"
  monthly=""
  for path in "$BACKUP_DIR"/db-${month_key}[0-9][0-9].db; do
    [ -f "$path" ] || continue
    if [ -z "$monthly" ] || [[ "$path" > "$monthly" ]]; then monthly="$path"; fi
  done
  if [ -n "$monthly" ]; then
    basename "$monthly" >> "$KEEP_LIST"
  fi
done

for path in "$BACKUP_DIR"/db-????????.db; do
  [ -f "$path" ] || continue
  base="$(basename "$path")"
  if ! grep -Fxq "$base" "$KEEP_LIST"; then
    rm -f "$path"
  fi
done

if [ "$(date +%u)" = "7" ]; then
  integrity="$(sqlite3 "$DB" 'PRAGMA integrity_check;')"
  if [ "$integrity" != "ok" ]; then
    echo "错误：SQLite integrity_check 失败：$integrity" >&2
    exit 2
  fi
fi

db_size="$(du -ch "$BACKUP_DIR"/db-*.db | tail -n 1 | awk '{print $1}')"
photo_size="$(du -sh "$BACKUP_DIR/photos" | awk '{print $1}')"
backup_size="$(du -sh "$BACKUP_DIR" | awk '{print $1}')"
echo "备份完成：$BACKUP_DB"
echo "数据库大小：$(du -h "$BACKUP_DB" | awk '{print $1}')（备份目录数据库：${db_size}）"
echo "照片大小：$photo_size"
echo "备份目录占用：$backup_size"
