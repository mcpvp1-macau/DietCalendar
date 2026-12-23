<p align="center">
  <img src="docs/images/readme/banner.zh-CN.svg" alt="DietCalendar 饮食日历——把每一餐记进日历。" width="100%">
</p>

<h1 align="center">DietCalendar · 饮食日历</h1>

<p align="center">
  <strong>将本地 AI、结构化营养数据与日历式体验融为一体的自主托管饮食日记。</strong>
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

饮食日历将饮食录入、营养计算和长期记录整合在同一个面向移动设备的应用中。从一张餐食照片、一段语音描述或一次手动输入开始，将食物名称、份量、营养数值和照片整理为与日期关联的结构化餐食记录。

项目面向个人使用与自主托管，以轻量 Web 前端连接本地 AI 服务和 SQLite 数据库。通过日历组织每一餐，通过食物库与个人储藏库积累可重复使用的营养数据，让日常记录更加连贯，也让过往饮食更容易查阅与分析。

## 界面一览

<p align="center">
  <img src="docs/images/t229/after-calendar.png" alt="月历：餐次标记、照片与每日总量" width="31%">
  <img src="docs/images/t229/after-day.png" alt="单日详情：餐次明细与营养汇总" width="31%">
  <img src="docs/images/t229/after-pantry.png" alt="储藏库：可重复使用的常用食物" width="31%">
</p>
<p align="center"><sub>月历 &nbsp; · &nbsp; 单日详情 &nbsp; · &nbsp; 储藏库</sub></p>

## 核心功能

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme/capture.svg" alt="" width="44"><br>
      <strong>多方式饮食录入</strong><br>
      拍摄一张或多张餐食照片，用语音描述食材和份量，或手动录入食物。支持区分用于 AI 识别的照片与单纯用于餐食存档的照片。
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme/nutrition.svg" alt="" width="44"><br>
      <strong>基于成分表的营养估算</strong><br>
      基于食物成分参考值与实际份量换算热量、蛋白质、脂肪和碳水化合物。逐项查看和修改食材、份量及营养数值，未匹配的食物采用类别估算。
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme/calendar.svg" alt="" width="44"><br>
      <strong>以日历为核心的记录体验</strong><br>
      在月历中查看餐次标记、照片缩略图和每日营养总量。点开日期查看早餐、午餐、晚餐与加餐的具体记录，并通过统计视图回顾长期饮食趋势。
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme/pantry.svg" alt="" width="44"><br>
      <strong>个人储藏库</strong><br>
      建立属于自己的常用食物与包装食品数据库。通过照片识别营养成分表或手动填写数值，保存默认份量及产品照片，记餐时直接复用。
    </td>
  </tr>
</table>

### 统计与日常使用

- **营养趋势：** 查看每日热量和蛋白质变化、三大营养素构成、不同餐次的平均数值，以及指定日期范围内的饮食统计。
- **Apple 健康导入：** 将兼容的能量消耗和体重记录纳入同一应用，在时间维度下对照相关数据。
- **移动端 PWA：** 在手机浏览器中打开并添加至主屏幕，通过配置好的私有网络在不同设备上使用同一应用。
- **便携式记录：** 支持将数据库与照片打包为 ZIP 备份，并从备份包恢复。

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

Docker 默认监听宿主机回环地址。配置可信的私有网络连接或具有身份验证的 HTTPS 访问后，即可在手机浏览器中打开应用，并将其添加至主屏幕。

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

热量、蛋白质、脂肪和碳水化合物均采用对应的参考成分值进行换算。类别估算机制补充食物库之外的食物记录，可编辑的食材、烹调油设置及基于规则的估算区间让计算过程更加透明。完整的匹配、换算与估算机制见[产品逻辑](docs/PRODUCT_LOGIC.md)。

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

系统将应用、存储与模型服务分层组织。FastAPI 提供 Web 界面及餐食 API；SQLite 保存结构化记录，照片和备份由本地文件系统管理。Ollama 负责图像与文本理解，本地 Whisper 负责音频转写。这一架构让 Docker 应用保持轻量，同时利用宿主机的模型运行环境。

## 拍照识别：设计与评测

拍照功能采用可核对的处理链路。[视觉提示词](app/services/vision.py)要求模型以 JSON 逐项输出食物名称、估计的可食用熟重、烹调方式和模型给出的置信度；有参照物时用于估计份量，并明确要求模型不直接计算热量。之后由应用匹配食物资料、执行营养换算与兜底规则，用户可以查看并修改结果。模型输出的置信度未经校准，不能视为准确概率。

### 真实餐食评测

2026 年 12 月 23 日，从一份个人饮食记录的 203 餐合格样本中，使用固定随机种子按记录热量分层抽取 **30 餐**，以每餐首张识别照片重新运行产品的识别及营养计算链路。测试使用本地 `qwen3-vl:4b-instruct`、temperature 0，以及应用内提示词（SHA-256 前 12 位 `72c6830b5b2a`）。其中 1 餐识别失败，下列比较基于 29 餐成功结果。

| 指标 | 与已有记录比较的结果 |
| --- | --- |
| 热量绝对相对差异：中位数 / 平均值 | 37.2% / 44.6% |
| 热量落在记录值 ±15% 内 | 5 / 29 餐（17.2%） |
| 总重量绝对相对差异中位数 | 29.7% |
| 至少包含一项类别粗估的餐次 | 14 / 29 餐 |

**如何解读：**对照记录本身是估计值，很多来自历史识别及人工修正，并非独立称重真值。因此，上述数据反映的是与已有记录的一致程度，不能当作绝对准确率；单人、小样本、单一模型的结果也不能推广到其他用户或配置。即使热量总值接近，食物名称仍可能识别错误。使用时应核对结果，不应将其作为精确控卡或医疗测量依据。

评测发现的主要问题包括食物认错、份量估计、食物库未匹配以及自动加油假设。后续将围绕食物别名与资料覆盖、份量参照、核对提示及独立称重基准开展改进。本次只评测了一个提示词版本，尚不能证明其相比旧版本提升了准确率。个人餐食照片及逐餐记录不在仓库公开。

## 数据与隐私

- **独立实例。** 在自有设备上部署，采用单用户访问模式。
- **可配置模型服务。** 照片识别与语音转写默认调用宿主机服务，模型推理请求按照设定的服务地址运行。
- **本地存储。** 数据库、餐食照片与备份均存放于配置的数据目录。
- **便携备份。** 支持将 SQLite 数据库、照片及清单导出为 ZIP 归档，并从归档恢复。
- **私有访问。** Docker 默认端口绑定至 `127.0.0.1`，使用口令登录；跨设备访问可通过可信私有网络或具有身份验证的 HTTPS 连接。

部署、数据存储与维护细节参见[运行手册](docs/RUNBOOK.md)。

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
| `DAILY_KCAL` / `PROTEIN_G` | 可配置的热量与蛋白质显示目标。 |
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

使用独立的临时数据目录运行测试：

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
| [界面设计研究](docs/T229_DESIGN_RESEARCH.md) | 界面设计原则与决策 |
| [贡献指南](CONTRIBUTING.md) | 开发与提交约定 |

欢迎提出可复现的问题报告或聚焦具体改进的贡献。请通过 [GitHub Issues](https://github.com/mcpvp1-macau/diet-calendar/issues) 反馈问题，并排除私有配置、真实数据库与餐食照片。

## 致谢与数据来源

内置食物参考数据库借鉴日本文部科学省（MEXT）、USDA FoodData Central 和《中国食物成分表》第 6 版（CFCT6）。标记为 `EST` 的条目属于估算值，详见[数据来源审计](docs/SEED_AUDIT.md)。

## 开源许可证

DietCalendar 采用 [MIT 许可证](LICENSE) 开源。

<p align="center">
  <img src="docs/images/readme/mark.svg" alt="DietCalendar 品牌标志" width="38"><br>
  <sub>由 <a href="https://github.com/mcpvp1-macau">mcpvp1-macau</a> 开发 · © 2026</sub>
</p>
