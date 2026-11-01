# DietCalendar 项目结构总表

> 一句话：手机浏览器 → Tailscale → Mac mini 上的 Docker 容器（FastAPI）→ SQLite；识别走宿主的 Ollama，语音走宿主的 local-whisper。照片和数据库都只在这台机器上。

---

## 一、运行时：东西跑在哪

```
┌──────────────────────────────────────────────────────────────┐
│ 手机 Safari（PWA，可添加到主屏）                               │
│   http://localhost:8790                │
└───────────────────────┬──────────────────────────────────────┘
                        │ Tailscale 私网（外网也能连，不暴露公网）
┌───────────────────────▼──────────────────────────────────────┐
│ Mac mini M4                                                   │
│                                                               │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │ Docker 容器 dietcal（镜像 dietcalendar-dietcal）         │ │
│  │   127.0.0.1:8790 → 容器内 8000                          │ │
│  │   内存上限 1 GB，常驻约 57 MB                            │ │
│  │   FastAPI + 静态前端 + SQLite                            │ │
│  │   数据卷：~/Documents/DietCalendar/data → /data                                 │ │
│  └───────┬─────────────────────────────┬───────────────────┘ │
│          │ host.docker.internal:11434  │ host.docker.internal:8791
│  ┌───────▼─────────────┐   ┌───────────▼─────────────────┐   │
│  │ Ollama              │   │ local-whisper               │   │
│  │ qwen3-vl:4b-instruct│   │ 宿主进程，127.0.0.1:8791    │   │
│  │ 看图 + 语音文本理解  │   │ faster-whisper small        │   │
│  │ (Metal GPU)         │   │ 语音/视频转文字(Metal)      │   │
│  └─────────────────────┘   └─────────────────────────────┘   │
│                                                               │
│  Tailscale Serve：8444 端口 → 127.0.0.1:8790                  │
└───────────────────────────────────────────────────────────────┘
```

为什么识别和转写不放在容器里：Docker 的 Linux VM 拿不到 Metal GPU，而且 faster-whisper 装进镜像要多 2 GB。容器通过 `host.docker.internal` 调宿主。

---

## 二、开机自启链（只有一条）

```
登录 macOS
  └─ launchd: local.dietcal.stack
       └─ ~/Library/Application Support/DietCalendar/autostart-runner.sh
            ├─ 1. 等 Docker Desktop 守护进程就绪（最多 5 分钟）
            ├─ 2. docker compose up -d      → 拉起 dietcal 容器
            ├─ 3. run-local-whisper.sh       → 拉起转写服务
            └─ 4. 等 app=200 且 stt ok 才退出
```

| 部件 | 位置 | 备注 |
|---|---|---|
| launchd 配置 | `~/Library/LaunchAgents/local.dietcal.stack.plist` | 唯一一个 |
| 启动入口脚本 | `~/Library/Application Support/DietCalendar/autostart-runner.sh` | **必须在这**：launchd 跑 `~/Documents` 下的脚本会被 TCC 拒绝 |
| 转写服务脚本 | `~/Library/Application Support/DietCalendar/run-local-whisper.sh` | 同上 |
| 说明 | `~/Library/Application Support/DietCalendar/README.txt` | 排查命令都在这 |
| Docker 自启 | Docker Desktop 设置 `AutoStart: true` | 系统级设置，不是文件 |

仓库里的 `scripts/start-dietcalendar.sh` 和 `scripts/run-local-whisper.sh` 是**同一份逻辑的副本**，用于手动排障；改逻辑要两边同步。

---

## 三、仓库文件表

仓库根：`~/Documents/DietCalendar/app`（约 4 MB，纯代码和文档）
数据根：`~/Documents/DietCalendar/data`（20 MB，数据库 + 照片 + 备份，不在仓库里）

### 3.1 后端代码 `app/`

| 文件 | 作用 |
|---|---|
| `main.py` | FastAPI 入口，路由注册，静态资源、BUILD 版本号注入 |
| `config.py` | 环境变量读取（Ollama 地址、模型名、STT 地址等） |
| `auth.py` | 单用户口令登录，cookie session |
| `db.py` | SQLite 连接、建表、迁移（`user_version`）、种子库幂等 upsert |
| `schemas.py` | Pydantic 请求/响应模型 |

**路由 `app/routers/`**

| 文件 | 接口 |
|---|---|
| `meals.py` | 餐次 CRUD、`/quick`、`/batch`、`/voice`、照片上传与识别触发、条目 PATCH |
| `calendar.py` | 月历数据、`remaining_kcal`、缩略图 |
| `stats.py` | 有效日统计、摄入 vs 消耗、体重趋势 |
| `expenditure.py` | 每日消耗、Apple 健康导入、体重 |
| `pantry.py` | 储藏库条目、多照片（营养表 1 张 + 外观 5 张） |
| `foods.py` | 种子库搜索 |
| `backup.py` | ZIP 备份、下载、删除、导入恢复 |
| `health.py` | `/healthz` |

**业务逻辑 `app/services/`**

| 文件 | 作用 |
|---|---|
| `vision.py` | 调 Ollama 看图，解析模型返回的食物+克数 |
| `nutrition.py` | `match_food` 名称匹配（照片路径）、生熟状态优先、烹调油推导 |
| `rough.py` | 粗估：17 类基准表 + 做法系数，不查种子库 |
| `food_aliases.py` | 语音专用：错字纠正表、别名表、修饰剥离、`match_voice_food` |
| `voice_meal.py` | 语音文本 → 食物清单（调 Ollama），储藏库意图分句判断 |
| `label_ocr.py` | 营养成分表 OCR 与解析 |
| `images.py` | 图片压缩（展示 1024、缩略图 400、`_vlm` 1024/q92、`_orig` 2048） |
| `storage.py` | 文件落盘、路径规划 |

### 3.2 前端 `app/static/`

| 文件 | 作用 |
|---|---|
| `index.html` | 单页骨架，无常驻 file input |
| `app.js` | 全部前端逻辑：5 个屏幕、弹层（dialog + visualViewport）、语音录音、上传队列 |
| `styles.css` | 全部样式：主题变量、吸顶、构成卡、日历 |
| `sw.js` | Service Worker，缓存名由 css+js 哈希生成 |

### 3.3 数据 `~/Documents/DietCalendar/data/`（不在仓库里，不进 git）

| 路径 | 内容 |
|---|---|
| `~/Documents/DietCalendar/data/dietcal.db` | SQLite 主库：meals / items / foods / pantry / pantry_photos / meal_photos / expenditure / weight |
| `~/Documents/DietCalendar/data/photos/YYYY/MM/DD/` | 每张照片 4 个文件：`x.jpg`(展示) `x_t.jpg`(缩略) `x_vlm.jpg`(模型输入) `x_orig.jpg`(原图) |
| `~/Documents/DietCalendar/data/backups/` | 手动 ZIP 备份（db + photos + manifest） |
| `~/Documents/DietCalendar/data/dietcal.db.pre-t186` | 最后一次数据校正前的库，唯一保留的备份 |

### 3.4 脚本 `scripts/`

| 文件 | 用途 | 谁在用 |
|---|---|---|
| `start-dietcalendar.sh` | 手动启动全栈（排障用） | 人 |
| `run-local-whisper.sh` | 启动转写服务 | 人 / 自动启动副本 |
| `install-dietcalendar-autostart.sh` | 生成 launchd plist（不加载） | 一次性 |
| `serve.sh` | 配置 Tailscale Serve 8444 → 8790 | 一次性 |
| `maintenance.sh` | 每周维护：清 7 天前镜像、构建缓存上限 2GB、日志上限 | Hermes cron（每周日 04:00） |
| `purge_orphans.py` | 清理无主照片文件和残留记录 | 手动 |
| `normalize_items.py` | 历史条目按当前规则重算（`--dry-run` 默认，`--apply` 写入） | 手动 |
| `eval_rough.py` | 粗估误差评估（分层抽样，改规则前后对比） | 手动 |
| `check_seed.py` | 种子库一致性校验（4/9/4 反算） | 手动 |
| `make_icons.py` | 生成 PWA 图标 | 一次性 |

### 3.5 测试 `tests/`

145 项 pytest，跑在容器里（不污染宿主环境）：
```bash
docker run --rm -v "$PWD:/work" -w /work --env-file .env dietcalendar-dietcal python -m pytest -q
```

### 3.6 文档 `docs/`（14 个，见 `docs/README.md` 索引）

| 必须保留 | 用途 |
|---|---|
| `PLAN.md` | 项目总规划，不改 |
| `DECISIONS.md` | 已定档的技术决策 |
| `RUNBOOK.md` | 部署、排障、回滚 |
| `SEED_AUDIT.md` / `SEED_EXPANSION_PLAN.md` / `SEED_EXPANSION_AUDIT.md` | 种子库来源与扩充清单 |
| `T114/T116/T117/T118_SOURCE_AUDIT.md` | 各批次逐条 EST 推算依据 |
| `T177-rough-evaluation.md` | 粗估误差实测，改规则前重跑 |
| `VLM_PIPELINE_DECISION.md` | 图片编码管线定档 |
| `PRD_MULTI_PHOTO.md` | 一餐多图产品约定 |

### 3.7 宿主侧服务 `tools/`

| 文件 | 作用 |
|---|---|
| `local-whisper-server.py` | FastAPI，`GET /health` + `POST /transcribe`，语音和视频共用，200 MB 上限，small 常驻 / large-v3 懒加载 |

---

## 四、日志与临时文件

| 路径 | 内容 |
|---|---|
| `/tmp/dietcal-stack.log` | 开机启动过程（启动链的日志） |
| `/tmp/dietcal-whisper.log` | 转写服务输出 |
| `~/.hermes/cron/jobs.json` | 每周维护任务的配置 |
| `~/.hermes/scripts/dietcal-maintenance.sh` | 每周维护的包装脚本（调用 `scripts/maintenance.sh`） |

---

## 五、依赖的外部服务

| 服务 | 地址 | 提供什么 |
|---|---|---|
| Ollama | `host.docker.internal:11434` | `qwen3-vl:4b-instruct`：看图识别、语音文本理解 |
| local-whisper | `host.docker.internal:8791` | faster-whisper small：语音/视频转文字 |
| Tailscale | 8444 端口 | 手机访问入口，仅 tailnet 内可见 |
| Docker Desktop | 127.0.0.1:8790 | 容器运行时 |

---

## 六、数据流

```
【拍照建餐】
手机拍照 → 压缩到 2048/q0.85 → 上传
  → 容器存 4 个衍生文件
  → 调 Ollama 看图 → 得到「食物名 + 克数 + 做法」
  → match_food 匹配种子库 → 匹配不上走 rough.estimate 粗估
  → 按每 100g 换算热量与三大营养素 → 落库

【语音建餐】
按住说话 → 录音（mp4/webm）→ 上传
  → 转发 local-whisper → 文字
  → food_aliases 纠错 → 调 Ollama 解析成食物清单
  → 分句判断「家里的/加你的」= 储藏库
  → 匹配 → 落库（音频用完即删，不留）

【改克数】
改克数 → per100 × grams / 100 重算（纯手填条目不联动）
  → 前端即时更新 → 500ms 后 PATCH 落库
```

---

## 七、常用命令

```bash
export PATH="$HOME/.docker/bin:$PATH"
cd ~/Documents/DietCalendar/app

# 看容器状态
docker compose ps --format '{{.Status}}'

# 重建上线（改前端必做）
docker compose build && docker compose up -d --force-recreate

# 确认前端版本号
curl -s http://127.0.0.1:8790/static/app.js | grep -o "const BUILD='[a-f0-9]*'"

# 跑测试
docker run --rm -v "$PWD:/work" -w /work --env-file .env dietcalendar-dietcal python -m pytest -q

# 手动启动全栈
bash scripts/start-dietcalendar.sh

# 触发开机任务（不用重启）
osascript -e 'do shell script "launchctl kickstart -k gui/$(id -u)/local.dietcal.stack"'

# 看启动日志
tail -20 /tmp/dietcal-stack.log
```

---

## 八、数据库主要表

| 表 | 内容 |
|---|---|
| `meals` | 一餐：时间、餐段、油量策略、状态（pending/ready/failed）、备注 |
| `items` | 一条食物：克数、做法、热量与三大营养素、`food_id` / `pantry_id`、`rough*` 系列、`manual` |
| `foods` | 种子库 1030 条：每 100g 营养、来源标记（USDA/EST） |
| `pantry` | 储藏库：自建食物，每 100g 营养 |
| `pantry_photos` | 储藏库照片：`kind` = label / product，position 排序 |
| `meal_photos` | 一餐的照片，含识别状态 |
| `expenditure` | 每日消耗（手动或 Apple 健康导入） |
| `weight` | 体重记录 |
