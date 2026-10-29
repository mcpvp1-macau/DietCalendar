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

## 4. 存储与清理

应用数据只有一份，位于挂载卷 `data/`：`data/dietcal.db` 和 `data/photos/`。系统没有任何副本或备份，误删后不可恢复；不要直接删除 `data/`。

照片原图在写入前已降采样到长边 2048 像素，约 500 KB/张。按每天三餐估算，照片约增长 1.3 GB/年，实际取决于图片内容。

容器日志使用 `json-file` 驱动，单个日志文件上限 10 MB，最多保留 3 个，合计上限 30 MB（配置已写入 `docker-compose.yml`）。

构建缓存和悬空镜像每周清理一次：

```bash
bash scripts/maintenance.sh
```

- 构建缓存上限 2 GB，超出时按 LRU 淘汰。
- 悬空镜像按 7 天清理，保留近期可回滚的镜像。
- Docker Images + Build Cache 合计超过 3 GB，或 `data/` 超过 3 GB 时，脚本输出告警。

SQLite 数据库超过 50 MB 时，脚本才会自动执行 `VACUUM`。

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
