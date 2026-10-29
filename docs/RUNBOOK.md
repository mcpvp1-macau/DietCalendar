# 饮食日历运维手册

以下命令均在项目根目录执行：

## 1. 启动与停止

```bash
docker compose up -d
curl -fsS http://127.0.0.1:8790/healthz
docker compose down
```

首次部署或代码更新时直接使用 `docker compose up -d --build`。

## 2. 重启与健康检查

```bash
docker compose restart dietcal
curl -fsS http://127.0.0.1:8790/healthz
docker compose ps
```

健康检查失败时，先看第 3 节日志；不要直接删除 `data/`。

## 3. 查看日志与重建镜像

```bash
docker compose logs -f --tail=100
docker compose logs --tail=200 dietcal
docker compose up -d --build --force-recreate
```

按 `Ctrl-C` 只退出日志跟随，不会停止容器。

## 4. 备份与恢复

手动备份和查看备份日志：

```bash
bash scripts/backup.sh
ls -lh "$HOME/Documents/饮食备份"/db-*.db
```

恢复指定数据库时，先停容器，再替换数据库，最后启动容器：

```bash
docker compose down
cp "$HOME/Documents/饮食备份/db-20261029.db" data/dietcal.db
docker compose up -d
curl -fsS http://127.0.0.1:8790/healthz
```

恢复前建议先把当前 `data/dietcal.db` 另存一份；照片备份位于备份目录的 `photos/`，需要时用 `rsync -a "$HOME/Documents/饮食备份/photos/" data/photos/` 恢复。不要在容器运行时直接覆盖 SQLite 文件。

## 5. 换端口

例如把宿主端口从 8790 改为 8791，同时把 Tailscale Serve 的后端目标改为 8791：

```bash
sed -i.bak 's/127\.0\.0\.1:8790:8000/127.0.0.1:8791:8000/' docker-compose.yml
docker compose up -d --force-recreate
LOCAL_PORT=8791 bash scripts/serve.sh
curl -fsS http://127.0.0.1:8791/healthz
```

若还要更换手机访问的 HTTPS 端口，例如 8445：

```bash
HTTPS_PORT=8445 LOCAL_PORT=8791 bash scripts/serve.sh
```

## 6. 常见故障排查

```bash
# 识别超时：确认容器和 Ollama 都在运行，再看最近日志
docker compose ps && docker compose logs --tail=200 dietcal
curl -fsS http://127.0.0.1:11434/api/tags

# 401：重新登录，确认 .env 的 PASSCODE/APP_SECRET 已设置
grep -E '^(PASSCODE|APP_SECRET)=' .env

# 图片 404：确认照片文件仍在 data/photos，且容器已重启
find data/photos -type f | head
docker compose restart dietcal

# Tailscale 掉线：确认登录状态并重新设置 8444 → 8790
tailscale status
bash scripts/serve.sh

# Docker 没启：确认 Docker Desktop 已启动，再检查引擎
docker info
docker compose ps
```

如果 `docker info` 报无法连接 daemon，先打开 Docker Desktop；如果识别仍超时，检查宿主 Ollama 是否监听 11434，以及 `.env` 中的模型名是否存在。

## 7. 存储增长与清理

按每天三餐估算，新上传照片的归档图长边最多 2048 像素、JPEG 质量 90，连同展示图和缩略图预计 `data/photos/` 增长约 1.3 GB/年；实际取决于图片内容，旧照片不会自动压缩。`data/dietcal.db` 预计每年仅增长数 MB。备份目录的 `photos/` 是照片的 rsync 镜像，也预计增长约 1.3 GB/年；数据库快照体积较小，保留最近 14 份，另保留最近 6 个自然月各月最新的一份（可能与前 14 份重合）。

每周可手动运行以下命令，也可将其加入本机定时任务：

```bash
bash scripts/maintenance.sh
```

脚本打印清理前后的 Docker 空间和 `data/` 大小，清理超过 168 小时的未使用镜像和构建缓存；数据库大于 50 MiB 时执行 SQLite `VACUUM`。容器日志使用 `json-file` 驱动，每个日志文件最多 10 MB，保留 3 个；修改日志配置后需执行 `docker compose up -d --force-recreate` 才会生效。脚本遇到错误会打印提示并继续执行。
