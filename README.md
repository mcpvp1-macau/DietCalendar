<p align="center">
  <img src="docs/images/banner.svg" alt="DietCalendar 饮食日历 · 把每一餐记进日历" width="100%">
</p>

# 饮食日历 DietCalendar

用照片、语音或手动输入记下每一餐，在日历里查看热量、蛋白质、脂肪和碳水。

![MIT 许可证](https://img.shields.io/badge/license-MIT-2f855a)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776ab)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ed)

<p align="center">
  <img src="docs/images/home.png" alt="月历：每日热量、餐次圆点和照片缩略图" width="230">
  <img src="docs/images/meal.png" alt="单日详情：能量构成、午餐和晚餐" width="230">
  <img src="docs/images/pantry.png" alt="储藏库：常用食物及每百克营养" width="230">
</p>
<p align="center"><sub>月历 · 单日详情 · 储藏库｜演示数据</sub></p>

## 它是什么

饮食日历是 mcpvp1-macau 开发的单用户、本地部署饮食记录工具。手机浏览器可将它添加到主屏幕，作为 PWA 使用。启用宿主机上的 Ollama 和 Whisper 后，可以用本地模型从照片或录音整理出食物和份量。

## 功能

| 你可以 | 应用会 |
| --- | --- |
| 拍照或选图 | 用本地视觉模型估计食物和份量，匹配营养成分表后按每百克换算，未匹配的食物按类别粗估 |
| 说出吃了什么 | 用本地 Whisper 转写录音，再由 Ollama 从文字中提取食物和克数 |
| 手动记餐、保存常用食物 | 从食物库选取食物或手填营养值，也可把包装食品的营养标签录入储藏库 |
| 翻阅日历、查看统计 | 按日查看餐次和营养汇总，在适用的餐次查看热量估计区间 |

## 架构

```mermaid
flowchart LR
    Browser["手机浏览器 · PWA"] --> App["FastAPI + 静态前端"]
    App --> Data["SQLite · 照片 · 备份"]
    App --> Ollama["宿主机 Ollama · 图像与文本"]
    App --> Whisper["宿主机 local-whisper · 语音转写"]
```

## 5 分钟上手

### Docker Compose

安装 Docker 和 Compose，在仓库根目录运行下面的命令。复制配置后，编辑 `.env`，填入 4–12 位数字的 `PASSCODE`，并将生成的随机值填入 `APP_SECRET`，再启动服务。

```bash
cp .env.example .env
openssl rand -hex 32
# 编辑并保存 .env 后运行
docker compose up -d --build
```

打开 **http://127.0.0.1:8790**，用设置的口令登录。手动记餐、日历和统计可直接使用。

```bash
curl -fsS http://127.0.0.1:8790/healthz
```

### 启用照片识别和语音录入

- 在宿主机启动 Ollama，运行 `ollama pull qwen3-vl:4b-instruct` 下载默认模型。
- 语音录入需要宿主机上的 FFmpeg、faster-whisper 和本地缓存的 `small` 模型。让 `WHISPER_PYTHON` 指向装有 faster-whisper、FastAPI、Uvicorn 和 python-multipart 的 Python 环境，然后运行 `./scripts/run-local-whisper.sh`。
- Docker Desktop 通过 `host.docker.internal` 访问宿主机。其他环境可用下表的 `OLLAMA_URL` 和 `STT_URL` 指定容器可达的本地服务地址。

## 配置

| 变量 | 默认值或用途 |
| --- | --- |
| `PASSCODE` | 必填，4–12 位数字，单用户登录口令 |
| `APP_SECRET` | 必填，会话签名密钥，使用随机生成的值 |
| `TZ` | `Asia/Shanghai`，决定日历与统计日期 |
| `OLLAMA_URL` | `http://host.docker.internal:11434/v1`，Ollama API 地址 |
| `VISION_MODEL` | `qwen3-vl:4b-instruct`，Ollama 模型名 |
| `DAILY_KCAL` | `2100`，默认每日热量目标（千卡） |
| `PROTEIN_G` | `130`，默认每日蛋白质目标（克） |
| `DATA_DIR` | 应用进程的数据根目录。本地开发可在启动前导出，脚本默认用 `~/Documents/DietCalendar/dev-data` |
| `DIETCAL_DATA_DIR` | Docker 数据卷的宿主机目录，默认 `~/Documents/DietCalendar/data`，挂载到容器的 `/data` |
| `STT_URL` | Whisper 服务地址。Docker 默认 `http://host.docker.internal:8791`，本地开发默认 `http://127.0.0.1:8791` |

## 数据与隐私

默认部署的数据库、照片和备份都保存在本机，无云端账户或同步。照片保存在 `data/photos/`，与 `data/dietcal.db` 同属数据目录，位置随数据卷设置而变。照片识别和语音转写默认由宿主机服务处理。应用供单人使用，默认仅监听本机回环地址。

## 目录结构

```text
app/        FastAPI、SQLite 初始化和静态 PWA
assets/     标志的源文件
docs/       产品逻辑、设计决策和营养数据来源审计
scripts/    开发启动和维护脚本
tests/      pytest 测试
tools/      宿主机语音服务
```

## 开发与测试

本地开发需要 Python 3.12 和已填好的 `.env`。下例使用 8792 端口，可与默认的 Docker 实例并行运行。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
DEV_PORT=8792 OLLAMA_URL=http://127.0.0.1:11434/v1 ./scripts/dev.sh
```

在虚拟环境中运行测试，并为这一轮测试使用独立的数据目录。

```bash
(
  test_data="$(mktemp -d)"
  trap 'rm -rf -- "$test_data"' EXIT
  DATA_DIR="$test_data" python -m pytest -q
)
```

了解照片、语音和手动录入的处理流程，见[产品逻辑](docs/PRODUCT_LOGIC.md)和[项目结构](docs/PROJECT_MAP.md)。提交约定见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 致谢 / 来源

内置种子库参考日本文部科学省（MEXT）、USDA FoodData Central 和《中国食物成分表》第 6 版（CFCT6），标记为 `EST` 的条目是估算值，详见[种子库审计](docs/SEED_AUDIT.md)。

## 许可证

[MIT](LICENSE) © 2026 mcpvp1-macau
