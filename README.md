<p align="center">
  <img src="docs/images/readme/banner.en.svg" alt="DietCalendar — Every meal, in perspective." width="100%">
</p>

<h1 align="center">DietCalendar</h1>

<p align="center">
  <strong>A self-hosted food journal built around local AI, structured nutrition data, and a visual calendar.</strong>
</p>

<p align="center">
  <a href="LICENSE"><img src="docs/images/readme/badge-license.svg" alt="MIT License" height="28"></a>
  <img src="docs/images/readme/badge-python.svg" alt="Python 3.12" height="28">
  <img src="docs/images/readme/badge-hosted.svg" alt="Self-hosted" height="28">
</p>

<p align="center">
  <strong>English</strong> · <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#quickstart">Quickstart</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#privacy--data">Privacy</a> ·
  <a href="docs/README.md">Documentation</a>
</p>

---

DietCalendar brings meal capture, nutrition calculation and long-term food journaling into one mobile-first experience. A photo, a voice description or a manual entry becomes a structured meal record, combining food names, portions, nutrition values and photos with the date of each meal.

Built for personal use and self-hosting, DietCalendar connects a lightweight web interface to local AI services and a SQLite database. Its calendar makes a collection of individual meals easy to navigate, while reusable food entries and reference-based calculations keep everyday logging consistent.

## Interface

<p align="center">
  <img src="docs/images/t229/after-calendar.png" alt="Monthly calendar showing meal markers, photos and daily totals" width="31%">
  <img src="docs/images/t229/after-day.png" alt="Daily overview with meal entries and nutrition summaries" width="31%">
  <img src="docs/images/t229/after-pantry.png" alt="Personal pantry with reusable food entries" width="31%">
</p>
<p align="center"><sub>Calendar &nbsp; · &nbsp; Daily overview &nbsp; · &nbsp; Personal pantry</sub></p>

## Features

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme/capture.svg" alt="" width="44"><br>
      <strong>Flexible meal capture</strong><br>
      Capture a meal from one or more photos, describe its ingredients and quantities by voice, or enter foods manually. Choose which photos are used for recognition and which are kept as part of the meal archive.
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme/nutrition.svg" alt="" width="44"><br>
      <strong>Composition-aware estimates</strong><br>
      Calculate energy, protein, fat and carbohydrates from food reference values and portion weight. Review individual ingredients, edit their amounts and use category-based estimates for unmatched foods.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme/calendar.svg" alt="" width="44"><br>
      <strong>Calendar-first review</strong><br>
      Browse a visual monthly calendar with meal markers, photo thumbnails and daily totals. Open a day to explore breakfast, lunch, dinner and snacks, then use statistics to compare nutrition patterns over time.
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme/pantry.svg" alt="" width="44"><br>
      <strong>A personal pantry</strong><br>
      Build a reusable library of packaged foods and everyday ingredients. Scan a nutrition label or enter values manually, save a default portion and product photos, and add the item to future meals.
    </td>
  </tr>
</table>

### Insights and everyday use

- **Nutrition trends:** Explore daily energy and protein values, macronutrient composition, average values by meal type and summaries for a selected date range.
- **Apple Health import:** Bring compatible energy expenditure and weight records into the same journal for longitudinal comparisons.
- **Mobile-first PWA:** Open DietCalendar in a mobile browser, add it to your home screen and use the same application across your devices through your configured private network.
- **Portable journal:** Export and restore the database and photos as a ZIP archive.

## Quickstart

### 1. Start the application

You'll need Git, Docker with Compose, and OpenSSL (for generating a session-signing secret).

```bash
git clone https://github.com/mcpvp1-macau/diet-calendar.git
cd diet-calendar
cp .env.example .env
openssl rand -hex 32
```

Edit `.env` before starting: set `PASSCODE` to a 4–12 digit login code and paste the newly generated random value into `APP_SECRET`. Keep both private.

```bash
docker compose up -d --build
```

Open [http://127.0.0.1:8790](http://127.0.0.1:8790) and sign in with your passcode. Manual meal logging, the calendar and statistics are ready without an AI model.

Check whether the service is responding:

```bash
curl -fsS http://127.0.0.1:8790/healthz
```

### 2. Enable local AI (optional)

| Capability | Host-side service | Setup |
| --- | --- | --- |
| Photo recognition and text parsing | [Ollama](https://ollama.com/) | Start Ollama and run `ollama pull qwen3-vl:4b-instruct`. |
| Voice transcription | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Install FFmpeg, cache the `small` model, and configure the local Whisper service below. |

For voice input, set `WHISPER_PYTHON` to the Python executable in an environment containing `faster-whisper`, `fastapi`, `uvicorn` and `python-multipart`. Run the host-side transcription server from the repository root:

```bash
./scripts/run-local-whisper.sh
```

Docker Desktop reaches host-side services through `host.docker.internal`. On other container environments, set `OLLAMA_URL` and `STT_URL` to local service addresses reachable from the container. Model downloads may require internet access and adequate disk space.

### 3. Access it on your phone (optional)

The default Docker deployment listens on the host's loopback interface. Configure a trusted private-network route or authenticated HTTPS access for your mobile devices, then open DietCalendar in your browser and add it to the home screen.

## How it works

DietCalendar separates **recognition** from **nutrition calculation**. The model proposes food names and portions; matching and arithmetic happen in the application.

```mermaid
flowchart TD
    P["Photo"] --> V["Ollama · image recognition"]
    A["Voice"] --> W["Local Whisper · transcription"]
    W --> T["Ollama · food extraction"]
    V --> F["Food and portion candidates"]
    T --> F
    F --> M{"Food or pantry match?"}
    M -->|Matched| C["Scale reference values by weight"]
    M -->|Unmatched| E["Category-based estimate"]
    U["Manual entry"] --> C
    U --> X["Custom nutrition values"]
    C --> D["SQLite meal journal"]
    E --> D
    X --> D
    D --> R["Review and edit"]
    R --> D
    D --> J["Calendar · daily overview · statistics"]
```

For matched foods, the calculation is based on each saved per-100 g value:

```text
Portion nutrition = nutrition per 100 g × portion weight (g) / 100
```

Energy, protein, fat and carbohydrates follow the same reference-based calculation. Category estimates extend coverage to foods outside the reference library, while editable ingredients, cooking-oil settings and rule-based estimation ranges make the calculation process visible. The [product logic](docs/PRODUCT_LOGIC.md) documents how food matching, rescaling and estimation work.

### Architecture

```mermaid
flowchart LR
    B["Mobile browser / PWA"] --> API["FastAPI + static frontend"]
    API --> S[("SQLite / photos / backups")]
    API --> O["Host · Ollama"]
    API --> W["Host · local Whisper"]
```

| Layer | Technology |
| --- | --- |
| Web interface | HTML, CSS, JavaScript, Service Worker |
| Application | Python 3.12, FastAPI |
| Storage | SQLite, local filesystem |
| Optional local AI | Ollama, Qwen3-VL, faster-whisper |
| Deployment | Docker Compose |

The application, database and model services are kept in separate layers. FastAPI serves the web interface and meal APIs; SQLite stores structured records, with photos and backups on the filesystem. Ollama handles visual and text understanding, while local Whisper processes audio. This keeps the Docker application lightweight and lets AI services use the host environment.

## Photo recognition: design and evaluation

Photo recognition is designed as a reviewable pipeline rather than a single calorie prediction. The [vision prompt](app/services/vision.py) requests a structured JSON list of food names, estimated edible cooked weights, cooking methods and model-reported confidence. It asks the model to use visible objects as portion references and explicitly excludes calorie numbers. The application then matches foods to reference data, applies its calculation and fallback rules, and lets the user review the result. Confidence is a model output, not a calibrated probability.

### Real-meal evaluation

On 23 December 2026, a local evaluation replayed the production recognition and nutrition-calculation pipeline on **30 stratified meals**, sampled with a fixed seed from 203 eligible meals in one personal journal. It used the first recognition photo per meal, `qwen3-vl:4b-instruct`, temperature 0 and the application prompt (SHA-256 prefix `72c6830b5b2a`). One meal failed recognition; the following comparisons use the 29 returned results.

| Measure | Result compared with existing records |
| --- | --- |
| Median / mean absolute relative energy difference | 37.2% / 44.6% |
| Within ±15% of recorded energy | 5 of 29 (17.2%) |
| Median absolute relative total-weight difference | 29.7% |
| Meals containing at least one category-based fallback | 14 of 29 |

**Interpretation:** the reference records were themselves estimates, often from earlier recognition and user corrections, not independently weighed ground truth. These figures describe agreement with those records, not absolute accuracy; the small, single-user sample and one model cannot establish performance for other users or configurations. A close calorie total can also hide incorrect food identification. Estimates require user review and should not be treated as precise dietary or medical measurements.

The evaluation exposed recurring issues: food misidentification, portion estimation, unmatched foods and automatic cooking-oil assumptions. These findings guide future work on food aliases and reference coverage, portion cues, review prompts and an independently weighed benchmark. The current study evaluated one prompt; it does not demonstrate an improvement over earlier prompts. Personal meal photos and individual records are not published.

## Privacy & data

- **Your own instance.** Run the application on your chosen hardware with single-user access.
- **Configurable model services.** Photo recognition and voice transcription use host-side endpoints by default; inference requests follow the endpoints you configure.
- **Local storage.** The database, meal photos and backups live within the configured data directory.
- **Portable backups.** Export and restore the journal as a ZIP archive containing its SQLite database, photos and manifest.
- **Private access.** The default Docker port is bound to `127.0.0.1`, with passcode-based login. For access from other devices, use a trusted private network or authenticated HTTPS.

The [runbook](docs/RUNBOOK.md) covers deployment, storage and maintenance.

## Configuration

Each instance is configured through environment variables.

| Variable | Default / purpose |
| --- | --- |
| `PASSCODE` | Required; 4–12 digit login code. |
| `APP_SECRET` | Required; randomly generated session-signing secret. |
| `TZ` | `Asia/Shanghai`; calendar and statistics timezone. |
| `OLLAMA_URL` | `http://host.docker.internal:11434/v1`; Ollama-compatible API endpoint. |
| `VISION_MODEL` | `qwen3-vl:4b-instruct`; model used for recognition. |
| `STT_URL` | `http://host.docker.internal:8791` in Docker; `http://127.0.0.1:8791` in local development. |
| `DAILY_KCAL` / `PROTEIN_G` | Configurable energy and protein display targets. |
| `DATA_DIR` | Application data root; local development defaults to `~/Documents/DietCalendar/dev-data`. |
| `DIETCAL_DATA_DIR` | Host data directory for Docker; defaults to `~/Documents/DietCalendar/data`, mounted as `/data`. |

See [`.env.example`](.env.example) for the configuration template.

## Development

Use Python 3.12 and a configured `.env`. The example below starts a separate development instance on port 8792.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
DEV_PORT=8792 OLLAMA_URL=http://127.0.0.1:11434/v1 ./scripts/dev.sh
```

Run the test suite against an isolated, temporary data directory:

```bash
(
  test_data="$(mktemp -d)"
  trap 'rm -rf -- "$test_data"' EXIT
  DATA_DIR="$test_data" python -m pytest -q
)
```

<details>
<summary><strong>Repository structure</strong></summary>

```text
app/        FastAPI application, SQLite and static PWA
assets/     Application logo source files
docs/       Product logic, design decisions and data-source audits
scripts/    Development and maintenance scripts
tests/      pytest test suite
tools/      Host-side transcription service
```

See the [project map](docs/PROJECT_MAP.md) for a more detailed overview.

</details>

## Documentation & contributing

| Resource | Description |
| --- | --- |
| [Documentation index](docs/README.md) | Design decisions and technical notes |
| [Product logic](docs/PRODUCT_LOGIC.md) | Recognition, matching and calculation rules |
| [Operations runbook](docs/RUNBOOK.md) | Deployment and maintenance |
| [Nutrition data audit](docs/SEED_AUDIT.md) | Reference sources and estimated entries |
| [Interface design study](docs/T229_DESIGN_RESEARCH.md) | Design principles and interface decisions |
| [Contributing guide](CONTRIBUTING.md) | Development and commit conventions |

Bug reports and focused contributions are welcome. Please use [GitHub Issues](https://github.com/mcpvp1-macau/diet-calendar/issues) for reproducible reports, and exclude private configuration, databases and meal photos.

## Acknowledgments

The built-in food reference dataset draws on the Japanese Ministry of Education, Culture, Sports, Science and Technology (MEXT), USDA FoodData Central, and the sixth edition of the Chinese Food Composition Tables (CFCT6). Entries labeled `EST` are estimates. Refer to the [source audit](docs/SEED_AUDIT.md) for details.

## License

DietCalendar is open-source software released under the [MIT License](LICENSE).

<p align="center">
  <img src="docs/images/readme/mark.svg" alt="DietCalendar mark" width="38"><br>
  <sub>Made by <a href="https://github.com/mcpvp1-macau">mcpvp1-macau</a> · © 2026</sub>
</p>
