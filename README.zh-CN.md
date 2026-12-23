<p align="center">
  <img src="docs/images/readme/banner.zh-CN.svg" alt="DietCalendar 饮食日历——把每一餐记进日历。" width="100%">
</p>

<h1 align="center">DietCalendar · 饮食日历</h1>

<p align="center">
  <strong>融合本地 AI 与日历式记录体验的私有化饮食记录工具。</strong>
</p>

<p align="center">
  <a href="LICENSE"><img src="docs/images/readme/badge-license.svg" alt="MIT 许可证" height="28"></a>
  <img src="docs/images/readme/badge-python.svg" alt="Python 3.12" height="28">
  <img src="docs/images/readme/badge-hosted.svg" alt="自主托管" height="28">
</p>

<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong>
</p>

<p align="center">
  <a href="#核心功能">核心功能</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#工作原理">工作原理</a> ·
  <a href="#数据与隐私">数据与隐私</a> ·
  <a href="docs/README.md">项目文档</a>
</p>

---

饮食日历让每一餐都成为可以回顾的记录。拍摄食物照片、用语音描述吃了什么，或者手动录入；确认食物名称和份量后，即可在日历中查看餐次、热量与三大营养素。

它专为 **单人使用、自有设备部署** 而设计。配置本地模型后可以启用 AI 辅助录入，不安装模型也能正常手动记录。饮食记录保存在自己的 SQLite 数据库中，不依赖云端账户。

## 界面一览

<p align="center">
  <img src="docs/images/t229/after-calendar.png" alt="月历：餐次标记、照片与每日总量" width="31%">
  <img src="docs/images/t229/after-day.png" alt="单日详情：餐次明细与营养汇总" width="31%">
  <img src="docs/images/t229/after-pantry.png" alt="储藏库：可重复使用的常用食物" width="31%">
</p>
<p align="center"><sub>月历 &nbsp; · &nbsp; 单日详情 &nbsp; · &nbsp; 储藏库</sub></p>

<sub>项目真实界面，使用独立演示数据集。应用界面和技术文档目前以中文为主，项目首页提供中英文版本。</sub>

## 核心功能

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme/capture.svg" alt="" width="44"><br>
      <strong>多方式饮食录入</strong><br>
      通过照片、录音或手动输入记录餐食。使用本地 Ollama 理解图像，并通过本地 Whisper 完成语音转写。
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme/nutrition.svg" alt="" width="44"><br>
      <strong>基于成分表的营养估算</strong><br>
      将识别到的食物匹配营养参考数据，按每百克营养值与实际份量换算；无法匹配时按类别粗估。
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme/calendar.svg" alt="" width="44"><br>
      <strong>以日历为核心的记录体验</strong><br>
      浏览每日餐次、照片缩略图、热量与三大营养素汇总，并在统计视图中回顾趋势与活动记录。
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme/pantry.svg" alt="" width="44"><br>
      <strong>个人储藏库</strong><br>
      保存并重复使用常吃的食品，录入包装营养标签，还可以按实际情况修正份量与营养值。
    </td>
  </tr>
</table>

饮食日历是适配手机浏览器的渐进式 Web 应用（PWA），可添加至手机主屏幕。它还支持数据库与照片的 ZIP 备份，以及兼容的 Apple 健康消耗与体重记录导入。

> [!NOTE]
> 食物识别、份量和营养计算均可能存在误差，请在需要时检查并修正结果。适用餐次所展示的估算区间基于计算规则，并非经过临床验证的置信区间，也不代表饮食建议。

## 快速开始

### 1. 启动应用

准备 Git、支持 Compose 的 Docker，以及用于生成会话签名密钥的 OpenSSL。

```bash
git clone https://github.com/mcpvp1-macau/diet-calendar.git
cd diet-calendar
cp .env.example .env
openssl rand -hex 32
```

启动前编辑 `.env`：将 `PASSCODE` 设置为 4–12 位数字口令，把刚生成的随机值填入 `APP_SECRET`，并妥善保管两者。

```bash
docker compose up -d --build
```

打开 [http://127.0.0.1:8790](http://127.0.0.1:8790)，使用设定的口令登录。无需安装 AI 模型即可使用手动记餐、日历和统计功能。

检查服务状态：

```bash
curl -fsS http://127.0.0.1:8790/healthz
```

### 2. 启用本地 AI（可选）

| 功能 | 宿主机服务 | 配置方法 |
| --- | --- | --- |
| 照片识别与文本解析 | [Ollama](https://ollama.com/) | 启动 Ollama，运行 `ollama pull qwen3-vl:4b-instruct`。 |
| 语音转写 | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | 安装 FFmpeg、缓存 `small` 模型，并按下方说明启动本地语音服务。 |

语音录入需要将 `WHISPER_PYTHON` 指向包含 `faster-whisper`、`fastapi`、`uvicorn` 和 `python-multipart` 的 Python 环境中的解释器。在仓库根目录运行宿主机语音服务：

```bash
./scripts/run-local-whisper.sh
```

Docker Desktop 使用 `host.docker.internal` 访问宿主机服务。其他容器环境需要将 `OLLAMA_URL` 和 `STT_URL` 配置为容器能够访问的本地服务地址。首次下载模型可能需要联网及足够的磁盘空间。

### 3. 在手机上使用（可选）

Docker 默认将应用端口绑定到宿主机回环地址。如需手机访问，请配置可信的私有网络连接或具有身份验证的 HTTPS 部署，而不是直接将单用户服务暴露在公网。随后可在手机浏览器中打开对应地址并添加到主屏幕。

## 工作原理

饮食日历将 **AI 识别** 与 **营养计算** 分离：模型提供食物名称和份量的候选结果，食物匹配与数值计算则由应用程序执行。

```mermaid
flowchart TD
    P["照片"] --> V["Ollama · 图像识别"]
    A["语音"] --> W["本地 Whisper · 语音转写"]
    W --> T["Ollama · 食物提取"]
    V --> F["食物及份量候选结果"]
    T --> F
    F --> M{"是否匹配食物库或储藏库？"}
    M -->|匹配| C["按重量换算参考营养值"]
    M -->|未匹配| E["按类别粗估"]
    U["手动录入"] --> C
    U --> X["自定义营养值"]
    C --> D["SQLite 饮食记录"]
    E --> D
    X --> D
    D --> R["检查与修正"]
    R --> D
    D --> J["日历 · 当日详情 · 统计"]
```

对于匹配成功的食物，按储存的每百克成分值计算：

```text
实际份量的营养值 = 每百克营养值 × 食物重量（克）/ 100
```

热量、蛋白质、脂肪和碳水化合物均按相应成分值计算。识别与匹配可能存在误差；未匹配的食物采用类别粗估，烹调油的计算假设也可能影响结果。详细规则参见[产品逻辑](docs/PRODUCT_LOGIC.md)。

### 系统架构

```mermaid
flowchart LR
    B["手机浏览器 / PWA"] --> API["FastAPI + 静态前端"]
    API --> S[("SQLite / 照片 / 备份")]
    API --> O["宿主机 · Ollama"]
    API --> W["宿主机 · 本地 Whisper"]
```

| 层级 | 技术 |
| --- | --- |
| Web 界面 | HTML、CSS、JavaScript、Service Worker |
| 应用服务 | Python 3.12、FastAPI |
| 数据存储 | SQLite、本地文件系统 |
| 可选本地 AI | Ollama、Qwen3-VL、faster-whisper |
| 部署 | Docker Compose |

AI 服务在宿主机独立运行，应用容器本身无需包含模型运行环境。

## 数据与隐私

- **默认自主托管。** 不需要云端账户或云同步。
- **默认本地处理。** 默认 AI 地址指向宿主机服务；若主动配置远程模型地址，输入内容将发送至对应端点。
- **本地存储。** 数据库、餐食照片与备份均存放于配置的数据目录。
- **便携备份。** 支持将 SQLite 数据库、照片及清单导出为 ZIP 归档，并从归档恢复。
- **单用户设计。** Docker 默认端口绑定至 `127.0.0.1`；登录口令不能代替公网部署所需的安全措施。

根据实际需求将备份保存在独立于应用宿主机的位置。运维细节参见[运行手册](docs/RUNBOOK.md)。

## 配置

通过环境变量配置应用实例。

| 变量 | 默认值或用途 |
| --- | --- |
| `PASSCODE` | 必填，4–12 位数字登录口令。 |
| `APP_SECRET` | 必填，随机生成的会话签名密钥。 |
| `TZ` | `Asia/Shanghai`，决定日历与统计日期的时区。 |
| `OLLAMA_URL` | `http://host.docker.internal:11434/v1`，Ollama 兼容 API 地址。 |
| `VISION_MODEL` | `qwen3-vl:4b-instruct`，识别使用的模型。 |
| `STT_URL` | Docker 默认 `http://host.docker.internal:8791`；本地开发默认 `http://127.0.0.1:8791`。 |
| `DAILY_KCAL` / `PROTEIN_G` | 可配置的界面显示目标；应用默认值不等于饮食建议。 |
| `DATA_DIR` | 应用数据根目录；本地开发默认 `~/Documents/DietCalendar/dev-data`。 |
| `DIETCAL_DATA_DIR` | Docker 数据卷在宿主机的目录，默认 `~/Documents/DietCalendar/data`，挂载至 `/data`。 |

完整配置模板见 [`.env.example`](.env.example)。

## 本地开发

本地开发需要 Python 3.12 和配置好的 `.env`。以下示例使用 8792 端口启动独立开发实例。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
DEV_PORT=8792 OLLAMA_URL=http://127.0.0.1:11434/v1 ./scripts/dev.sh
```

测试须使用独立的临时数据目录，不得将真实饮食数据用于测试。

```bash
(
  test_data="$(mktemp -d)"
  trap 'rm -rf -- "$test_data"' EXIT
  DATA_DIR="$test_data" python -m pytest -q
)
```

<details>
<summary><strong>项目目录结构</strong></summary>

```text
app/        FastAPI 应用、SQLite 和静态 PWA
assets/     应用标志源文件
docs/       产品逻辑、设计决策和营养数据来源审计
scripts/    开发与维护脚本
tests/      pytest 测试
tools/      宿主机语音转写服务
```

详见[项目结构总表](docs/PROJECT_MAP.md)。

</details>

## 文档与贡献

| 资源 | 说明 |
| --- | --- |
| [文档索引](docs/README.md) | 设计决策与技术记录 |
| [产品逻辑](docs/PRODUCT_LOGIC.md) | 识别、匹配和营养计算规则 |
| [运行手册](docs/RUNBOOK.md) | 部署与维护 |
| [营养数据审计](docs/SEED_AUDIT.md) | 参考数据来源与估算条目 |
| [贡献指南](CONTRIBUTING.md) | 开发与提交约定 |

欢迎提出可复现的问题报告或聚焦具体改进的贡献。请通过 [GitHub Issues](https://github.com/mcpvp1-macau/diet-calendar/issues) 反馈问题，并排除私有配置、真实数据库与餐食照片。

## 致谢与数据来源

内置食物参考数据库借鉴日本文部科学省（MEXT）、USDA FoodData Central 和《中国食物成分表》第 6 版（CFCT6）。标记为 `EST` 的条目属于估算值，详见[数据来源审计](docs/SEED_AUDIT.md)。

界面演示图片及其设计背景记录于 [T229 界面研究](docs/T229_DESIGN_RESEARCH.md)。

## 开源许可证

DietCalendar 采用 [MIT 许可证](LICENSE) 开源。

<p align="center">
  <img src="docs/images/readme/mark.svg" alt="DietCalendar 品牌标志" width="38"><br>
  <sub>由 <a href="https://github.com/mcpvp1-macau">mcpvp1-macau</a> 开发 · © 2026</sub>
</p>
