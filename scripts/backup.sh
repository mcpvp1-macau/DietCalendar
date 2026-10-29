#!/usr/bin/env bash
# 下一轮实现：sqlite3 .backup、rsync 照片，并保留 14 日备份。
# sqlite3 /data/dietcal.db ".backup /data/backups/db-$(date +%Y%m%d).db"
# rsync -a /data/photos/ /data/backups/photos/
