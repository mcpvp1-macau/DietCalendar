# 饮食日历 DietCalendar

饮食日历是mcpvp1-macau开发的单用户、本地部署饮食记录工具。它以日历整理每天吃了什么，并汇总热量和三大营养素。手机浏览器可以将 PWA 添加到主屏幕。

## 功能

- 拍照或选图建餐。本地视觉模型估计食物和份量，再按营养成分表的每百克数值换算。匹配不到时按食物类别粗估。
- 语音记餐。本地 Whisper 将录音转成文字，再由 Ollama 提取食物和克数。
- 手动录入、自定义食物和储藏库。可录入包装食品的营养标签，日后直接选取。
- 按日历查看餐次、热量与蛋白质、脂肪、碳水，展示适用餐次的热量估计区间。

## 架构

```text
Phone / browser
      |
      v
FastAPI + static PWA (Docker) ----> SQLite + photos (/data)
      |
      +-- host.docker.internal:11434 --> Ollama (vision + text)
      +-- host.docker.internal:8791  --> local-whisper (speech)
                                         Host machine
```

## 5 分钟上手

### Docker Compose

安装 Docker 和 Compose，在仓库根目录运行第一条命令后编辑 `.env`。填写自己的 `PASSCODE` 和随机生成的 `APP_SECRET`，再启动服务。

```bash
cp .env.example .env
# 生成随机密钥，将输出填入 .env 的 APP_SECRET
openssl rand -hex 32
# 编辑并保存 .env 后运行
docker compose up -d --build
```

打开 **http://127.0.0.1:8790**，用设置的口令登录。可用 `curl -fsS http://127.0.0.1:8790/healthz` 检查应用和数据库。手动记餐、日历和统计可直接使用。

### 本地开发

需要 Python 3.12 和已填好的 `.env`。先停止占用 8790 的实例，或以 `DEV_PORT=8792` 启动并访问对应端口。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
OLLAMA_URL=http://127.0.0.1:11434/v1 ./scripts/dev.sh
```

### 启用照片识别和语音录入

- 在宿主机启动 Ollama，运行 `ollama pull qwen3-vl:4b-instruct` 下载默认模型。
- 语音录入需要宿主机上的 FFmpeg、faster-whisper 和本地缓存的 `small` 模型。让 `WHISPER_PYTHON` 指向装有 faster-whisper、FastAPI、Uvicorn 和 python-multipart 的 Python 环境，然后运行 `./scripts/run-local-whisper.sh`。
- Docker Desktop 通过 `host.docker.internal` 访问宿主机。其他环境可用下表的 `OLLAMA_URL` 和 `STT_URL` 指定容器可达的本地服务地址。

## 配置

| 变量 | 默认值或用途 |
| --- | --- |
| `PASSCODE` | 必填，单用户登录口令 |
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

激活本地开发虚拟环境后运行。测试使用临时数据目录。

```bash
DATA_DIR="$(mktemp -d)" python -m pytest -q
```

从 [产品逻辑](docs/PRODUCT_LOGIC.md) 了解拍照、语音及手动录入如何形成餐次，再看 [项目结构](docs/PROJECT_MAP.md) 定位代码。[docs/](docs/) 有 30 多份文档，其中 13 份 `T*_SOURCE_AUDIT.md` 和其他审计记录保存了营养值的来源与推算依据。修改种子库时请保留相应证据。提交约定见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 许可证

[MIT](LICENSE) © 2026 mcpvp1-macau
