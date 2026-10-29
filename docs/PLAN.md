# 饮食日历（Diet Calendar）项目规划 v1

一台 Mac mini 上的单用户 PWA：手机拍照 → 本地视觉模型估克数 → 食物成分表换算热量/三大营养素 → 图片+数据存档 → 日历与统计。
**零云 token、零订阅、照片不出本机。**

---

## 0. 验收标准（一句话）

手机上从点「拍照」到看见可编辑的热量条目 ≤ 20 秒；每条记录都同时存着原图、识别明细和最终数字；打开日历能看到本月每天的总热量与缩略图，并能导出 CSV。

---

## 1. 现状与约束（已实测）

| 项 | 实测结果 | 对项目的影响 |
|---|---|---|
| 硬件 | Mac mini M4，16 GB 统一内存，1.7 TB 空闲 | 空间不是问题；内存是唯一硬约束 |
| Docker | **未安装**（无 docker / compose / colima / podman，也没有 brew） | M0 必须先装 Docker Desktop (ARM64) |
| 本地视觉 | Ollama 已跑，`qwen3-vl:4b-instruct` 3.3 GB，127.0.0.1:11434 | 识别直接用，不额外下载模型 |
| Tailscale | 1.104.2，`dietcal-host` = <tailscale-ip> | 新应用用 **8444** |
| iPhone | `iphone184` 100.110.182.46，此前离线 | 需要确认手机端 Tailscale 常开 |
| 系统 Python | 3.9.6 | 容器内用 3.12，不污染宿主 |
| 磁盘占用估算 | 每餐 2 张：原图 3 MB + 展示图 250 KB → 每天约 6.5 MB，**每年 2.3 GB** | 原图保留，不删 |

**关键架构事实：Docker 容器在 macOS 上拿不到 Metal GPU，容器里跑 Ollama 会退化成 CPU 推理（>2 分钟）。所以 VLM 留在宿主，容器只跑 Web 应用，通过 `host.docker.internal:11434` 调它。**

---

## 2. 架构

```
iPhone (Safari / 主屏 PWA)
   │  http://localhost:8790   (Tailscale 内网，无公网暴露)
   ▼
tailscale serve (TLS + 身份头)
   │  → 127.0.0.1:8790
   ▼
┌─────────────── Docker 容器 dietcal ───────────────┐
│ FastAPI + Uvicorn (1 worker)                      │
│  ├─ 静态前端（原生 JS，无构建）                    │
│  ├─ SQLite (WAL)  /data/dietcal.db                │
│  ├─ 图片卷       /data/photos/YYYY/MM/DD/…        │
│  └─ Pillow 预处理：HEIC→JPEG、EXIF 转正、长边 1024 │
└───────────────┬───────────────────────────────────┘
                │ http://host.docker.internal:11434/v1
                ▼
     宿主 Ollama  qwen3-vl:4b-instruct  (Metal GPU, 3.7 GB 常驻)
```

数据流：`上传 → 缩图 → VLM 出"食材+熟重克数"JSON → 名称匹配 foods 表 → 服务端算热量 → 存 meals/items → 前端确认页可改 → 日历/统计读库`。

**分工原则：模型只负责"是什么、多少克"，算术全部由代码按固定成分表完成。** 不让模型直接说热量——这是误差最大的一步。

---

## 3. 技术选型

| 层 | 选择 | 理由 / 拒绝的替代 |
|---|---|---|
| 容器 | Docker Desktop for Mac (ARM64)，VM 内存 3 GB、CPU 4 | 满足"跑在容器里"；Colima 更省内存但要手写 launchd，v1 先用 Desktop，卡内存再换 |
| 后端 | Python 3.12-slim + FastAPI + Uvicorn，1 worker | 单用户，SQLite 并发足够；不用 Postgres |
| 库 | SQLite WAL，`/data` 卷挂载 | 单文件备份、可直接 sqlite3 查 |
| 前端 | 单页原生 JS + CSS，无框架无构建 | 省掉 node 工具链和镜像层；图表用内联 SVG 手绘 |
| 图片 | Pillow + pillow-heif | iPhone HEIC 必须转码 |
| 识别 | 宿主 Ollama `/v1/chat/completions`，httpx，timeout 180 s | 复用已装模型；首次冷加载约 60–90 s，之后 15 s |
| 入口 | FastAPI 挂 `/`，`<input type="file" accept="image/*" capture="environment">` | iOS PWA 无 getUserMedia 相机权限，文件输入是唯一稳的路 |
| 部署 | docker compose，`restart: unless-stopped`，`127.0.0.1:8790:8000` | 只绑回环，公网无入口 |
| 反代 | `tailscale serve --bg --https=8444 http://127.0.0.1:8790` | 自动 Let's Encrypt 证书，tailnet 内 HTTPS |
| 备份 | launchd 每日 03:30：`sqlite3 .backup` + rsync 照片 | 保留 14 日 + 6 月 |

镜像体积预计 400–500 MB（含 pillow-heif 轮子），冷启动 <3 s。

---

## 4. 数据模型（建表草案）

```sql
foods(id, name, alias, category, kcal100, protein100, fat100, carb100,
      fiber100, default_g, source, verified)          -- 成分表，种子 ~300 条

meals(id, eaten_at, slot, photo_key, thumb_key, note,
      status,          -- pending|ready|failed|confirmed
      est_kcal, est_kcal_low, est_kcal_high, est_protein,
      vlm_raw,         -- 模型原始 JSON，便于回溯与调 prompt
      created_at)

items(id, meal_id, food_id, name_raw, name_norm, grams, method,
      kcal, protein, fat, carb, is_oil,
      confidence,      -- 0–1，来自模型 + 匹配质量
      user_edited)     -- 用户改过即置 1，作为以后调参的真值

aliases(id, raw_name, food_id, hits)   -- 模型说法 → 标准名，越用越准

targets(id, effective_from, kcal, protein_g, carb_g, fat_g)
settings(key, value)
```

索引：`meals(eaten_at)`、`items(meal_id)`、`foods(name)`。

---

## 5. 识别流水线（核心）

1. **预处理**：EXIF 转正；长边压到 1024 px（实测更大的图让 4B 模型返回空描述）；同时生成 400 px 缩略图。
2. **VLM 提示词**（单次调用，要求严格 JSON）：

```
你是食物分量估计器。看这张照片，逐项列出你看到的食物/饮品。
只输出 JSON，不要解释，不要给热量。
每项：name（中文常用名）、grams（可食部分熟重，整数）、
method（蒸/煮/炒/煎/炸/烤/生/其他）、confidence（0-1）。
有餐具、手掌、刻度时用它校准体积。
{"items":[{"name":"米饭","grams":180,"method":"蒸","confidence":0.8}],
 "reference":"无","notes":""}
```

3. **名称归一**：`aliases` 精确命中 → `foods.name` 精确 → 别名包含匹配 → 都没有则标 `unmatched`，前端提示从搜索框里选（不猜热量）。
4. **算术**（服务端，可复算）：
   `kcal = grams × kcal100 / 100`，蛋白/脂肪/碳水同理，取整到 5 kcal。
   默认加一行**烹调油**：炒/煎 +10 g（90 kcal），炸 +20 g，并标注"假设"。
5. **误差带**：`total × 0.85 ~ total × 1.15`，同时受各项 confidence 影响（<0.5 的项按 ±40% 计）。范围直接存库。
6. **确认页**：每项可改克数、换食物、删除、追加；保存即写 `items` + `user_edited`。
7. **失败处理**：超时/JSON 解析失败 → `status=failed`，原图保留，前端一键"重试识别"；重试不重传图片。

识别耗时预算：上传 2 s + 缩图 1 s + VLM 15 s（冷启动 90 s）+ 匹配 <50 ms ≈ **20 s**。

---

## 6. API

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/meals` | multipart 图片 + slot；返回 `{id, status:pending}`，后台任务跑识别 |
| GET | `/api/meals/{id}` | 轮询状态与条目（前端 1.5 s 一次） |
| PATCH | `/api/meals/{id}` | 保存修正后的条目、备注、时间 |
| DELETE | `/api/meals/{id}` | 软删（保留图 30 天） |
| GET | `/api/calendar?month=2026-10` | 每天：`kcal, protein, meals[], thumb` |
| GET | `/api/stats?from&to` | 日均、达标天数、蛋白均值、三餐分布 |
| GET | `/api/export.csv` | 全量导出 |
| GET | `/api/foods/search?q=` | 食物库搜索（确认页用） |
| POST | `/api/foods` | 新增自定义食物 |
| GET | `/media/{path}` | 图片，需登录 Cookie |
| GET | `/healthz` | 健康检查（含 Ollama 连通性） |

鉴权：单用户口令 → HMAC 签名 Cookie（30 天）；同时校验 `Tailscale-User-Login` 头，非 tailnet 来源直接 403。口令放 `.env`，不进代码库。

---

## 7. 界面（5 屏，手机优先）

1. **日历（首页）**：月视图，每格显示当日总 kcal + 1 张餐食缩略图，颜色按目标达标度（绿/黄/红）；底部固定「+ 拍照」大按钮；左右滑动切月。
2. **当天时间线**：早/午/晚/加餐分组，每条卡片 = 缩略图 + 总 kcal + 蛋白克数；点开进确认页；顶部显示 当日 kcal / 目标 与蛋白进度条。
3. **识别确认页**：大图在上；条目表（名称、克数输入、kcal、可删）；「+ 添加食物」；底部 合计 + 误差带 + 保存。
4. **统计**：近 7 / 30 / 90 天：日均 kcal、蛋白达标天数、主食/蛋白/脂肪占比条、日历热力图、周对比。
5. **设置**：目标 kcal 与蛋白、餐段定义、自定义食物、CSV 导出、识别模型信息（本地/耗时）。

设计约束：单手操作，主按钮在拇指区；图片懒加载；离线时显示「网络不可用（Tailscale 未连）」而不是空白。

---

## 8. 部署

```yaml
# docker-compose.yml（要点）
services:
  dietcal:
    build: .
    container_name: dietcal
    restart: unless-stopped
    ports: ["127.0.0.1:8790:8000"]
    volumes:
      - ./data:/data
    environment:
      TZ: Asia/Shanghai
      OLLAMA_URL: http://host.docker.internal:11434/v1
      VISION_MODEL: qwen3-vl:4b-instruct
    mem_limit: 1g
    cpus: 2
```

```bash
docker compose up -d --build
tailscale serve --bg --https=8444 http://127.0.0.1:8790
tailscale serve status        # 确认三条并存
```

- Docker Desktop 设「登录时启动」，容器 `unless-stopped` → 重启后自动恢复。
- 手机：Safari 打开 8444 地址 → 添加到主屏幕 → 之后像原生 App。
- 首次识别前可预热：`curl -s localhost:11434/api/generate -d '{"model":"qwen3-vl:4b-instruct","keep_alive":"10m"}'`，省掉 90 s 冷启动。

---

## 9. 备份与隐私

- 每日 03:30 launchd：`sqlite3 dietcal.db ".backup 备份/db-YYYYMMDD.db"` + `rsync -a photos/ 备份/photos/`；保留 14 日 + 每月 1 份 6 个月。
- 每周一次 `PRAGMA integrity_check`，失败即通知（走 Hermes 微信）。
- 隐私：照片和数据库只在本机；无外部 API；Tailscale 不开启 Funnel；容器只绑回环。

---

## 10. 里程碑（每步都有可验收产物）

| 阶段 | 内容 | 验收 | 估时 |
|---|---|---|---|
| **M0 环境** | 装 Docker Desktop；`hello-world`；容器内 `curl host.docker.internal:11434/api/tags` 拿到模型；`tailscale serve --https=8444` 指向临时 httpbin，手机能开 | 三件事各有一条命令输出为证 | 0.5 d |
| **M1 骨架** | FastAPI + SQLite + 登录 + 上传落盘 + `/media` 出图 | 手机拍照上传，`photos/2026/10/29/*.jpg` 出现，手机能看到原图 | 0.5–1 d |
| **M2 识别** | 预处理 + VLM + 匹配 + 算术 + 确认页 + 重试 | 10 张真实餐照跑通，条目可改，合计随克数实时变 | 1–1.5 d |
| **M3 日历统计** | 月历、当天时间线、7/30 天统计、CSV | 日历能翻月，数字与库一致（抽查 3 天手算对上） | 1 d |
| **M4 打磨** | PWA、离线提示、备份任务、开机自启、错误态 | 手机关 WiFi 只开 Tailscale 可用；重启机器后自动恢复 | 0.5 d |

合计 **3.5–4.5 个专注工作日**，按晚上做算 5–7 天。

---

## 11. 风险与对策

| 风险 | 概率 | 对策 |
|---|---|---|
| 国内拉 `python:3.12-slim` 超时 | 中 | 配 registry mirror（如 `docker.m.daocloud.io`）或走本机 clash 代理；只 build 一次 |
| 容器访问不到宿主 Ollama | 中 | M0 先用 curl 探针验证；失败则 Ollama 绑 `0.0.0.0:11434` + 仅允许 198.18/容器网段，或在宿主加 `socat 127.0.0.1:11435 → 11434` 转发 |
| 内存打架（Ollama 3.7 GB + Docker 3 GB + WebUI/Hermes） | 中 | 容器 `mem_limit 1g`；保持 `OLLAMA_MAX_LOADED_MODELS=1`；不在识别同时跑 whisper large-v3 |
| 4B 模型克数漂移（尤其盖浇饭、汤面） | 高 | 所有数字可编辑；±15% 误差带常显；油单独成行；汤类提示"只算固体" |
| HEIC / 竖拍方向错 | 中 | pillow-heif + `ImageOps.exif_transpose`，M1 就用 iPhone 原图验证 |
| iOS PWA 缓存旧版本 | 中 | service worker 只在 `index.html` 走网络优先，其余静态资源带 hash |
| 手机 Tailscale 掉线（历史上曾离线 20 h） | 中 | 前端失败态明确提示；iOS 设置里开 Tailscale 常驻 + 低电量模式例外 |
| 食物库不够、模型说的是"红烧肉盖饭" | 高 | 种子库以"菜品"为单位（80 条中餐菜），命中不了就退化为按主食+蛋白拆分选择 |

---

## 12. v1 明确不做

多用户 / 家人共享、云端同步、条码扫描、菜谱生成、Apple 健康写入、社交、地图、语音记账、离线队列上传、体重曲线（表结构预留，界面下一版）。

---

## 13. 默认参数（不同意再改）

- 目标热量 **2100 kcal/日**（BMR 1742，TDEE 约 2614，取 ~500 缺口）。
- 蛋白 **130 g/日**（1.78 g/kg）。
- 餐段：早餐 05:00–10:30，午餐 10:30–15:00，晚餐 15:00–21:30，加餐其余时段。
- 误差带 ±15%，烹调油默认 10 g。
- 端口 8790（宿主回环）/ 8444（tailnet HTTPS）。
- 食物库种子 300 条（主食 30、蛋白 40、蔬菜 40、水果 25、乳豆 25、中餐菜 80、饮品零食 40、油与调味 20），数值标注来源（中国食物成分表第 6 版 / USDA / 餐厅估算）。
