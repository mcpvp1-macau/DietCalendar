<p align="center">
  <img src="docs/images/banner.svg" alt="DietCalendar — Every meal, in perspective." width="100%">
</p>

<h1 align="center">DietCalendar</h1>

<p align="center">
  <strong>A private, self-hosted food journal with local AI and calendar-first tracking.</strong>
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

DietCalendar makes it easy to turn a meal into a record you can revisit. Take a photo, describe what you ate by voice, or enter it manually. Review the foods and portions, then see energy and macronutrients alongside your meals in a calendar.

It is built for **one person, on their own hardware**. AI-assisted logging uses locally hosted models when configured, while ordinary manual logging works without them. Your journal is stored in your own SQLite database, not a required cloud account.

## A closer look

<p align="center">
  <img src="docs/images/t229/after-calendar.png" alt="Monthly calendar showing meal markers, photos and daily totals" width="31%">
  <img src="docs/images/t229/after-day.png" alt="Daily overview with meal entries and nutrition summaries" width="31%">
  <img src="docs/images/t229/after-pantry.png" alt="Personal pantry with reusable food entries" width="31%">
</p>
<p align="center"><sub>Calendar &nbsp; · &nbsp; Daily overview &nbsp; · &nbsp; Personal pantry</sub></p>

<sub>Current interface, shown with the project's isolated demonstration dataset. The application UI and linked technical notes are primarily in Chinese; this README is available in English and Chinese.</sub>

## Features

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme/capture.svg" alt="" width="44"><br>
      <strong>Flexible meal capture</strong><br>
      Log from photos, voice recordings or manual entries. Use Ollama for image understanding and local Whisper transcription for voice input.
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme/nutrition.svg" alt="" width="44"><br>
      <strong>Composition-aware estimates</strong><br>
      Match recognized foods to nutrition references, scale per-100 g values by portion weight, and use category-based estimates when no match is found.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme/calendar.svg" alt="" width="44"><br>
      <strong>Calendar-first review</strong><br>
      Browse daily meal records, photo thumbnails, energy and macronutrient summaries. Review trends and activity records in the statistics view.
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme/pantry.svg" alt="" width="44"><br>
      <strong>A personal pantry</strong><br>
      Reuse frequently eaten foods, enter values from packaging labels, and adjust portions or nutrition values as needed.
    </td>
  </tr>
</table>

DietCalendar is a mobile-friendly Progressive Web App (PWA) that can be added to your phone's home screen. It also supports portable ZIP backups of the database and photos, and imports compatible Apple Health data for expenditure and weight records.

> [!NOTE]
> Food recognition, portions and nutrition values are estimates. Review the result and correct it when necessary. The application provides a rule-based estimation range for applicable meals; this is not a clinically validated confidence interval or a recommendation about what to eat.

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

By default, Docker binds the web application to the host's loopback interface. For mobile access, configure a trusted private-network route or an authenticated HTTPS deployment rather than exposing the single-user service directly to the internet. Open that address in your mobile browser and add the app to the home screen.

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

This applies to energy, protein, fat and carbohydrate values. Recognition and lookup can be imperfect; unmatched foods use a category-based estimate, and cooking-oil assumptions can affect the result. Read the [product logic](docs/PRODUCT_LOGIC.md) for matching, rescaling and estimation rules.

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

AI services run separately on the host so the app container does not need to include model runtimes.

## Privacy & data

- **Self-hosted by default.** No cloud account or cloud synchronization is required.
- **Local processing when configured.** The default AI endpoints point to host-side services. If you configure remote model endpoints, your inputs will be sent to those endpoints.
- **Local storage.** The database, meal photos and backups live within the configured data directory.
- **Portable backups.** Export and restore the journal as a ZIP archive containing its SQLite database, photos and manifest.
- **Single-user design.** The default Docker port is bound to `127.0.0.1`. The passcode is not a substitute for securing public-facing infrastructure.

Keep backups outside your application host as appropriate. See the [runbook](docs/RUNBOOK.md) for operational details.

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
| `DAILY_KCAL` / `PROTEIN_G` | Configurable display targets; application defaults are not dietary recommendations. |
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

Run tests with an isolated, temporary data directory. Never point test commands at your real journal.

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
| [Contributing guide](CONTRIBUTING.md) | Development and commit conventions |

Bug reports and focused contributions are welcome. Please use [GitHub Issues](https://github.com/mcpvp1-macau/diet-calendar/issues) for reproducible reports, and exclude private configuration, databases and meal photos.

## Acknowledgments

The built-in food reference dataset draws on the Japanese Ministry of Education, Culture, Sports, Science and Technology (MEXT), USDA FoodData Central, and the sixth edition of the Chinese Food Composition Tables (CFCT6). Entries labeled `EST` are estimates. Refer to the [source audit](docs/SEED_AUDIT.md) for details.

The demo images and interface design context are documented in the [T229 design study](docs/T229_DESIGN_RESEARCH.md).

## License

DietCalendar is open-source software released under the [MIT License](LICENSE).

<p align="center">
  <img src="docs/images/readme/mark.svg" alt="DietCalendar mark" width="38"><br>
  <sub>Made by <a href="https://github.com/mcpvp1-macau">mcpvp1-macau</a> · © 2026</sub>
</p>
