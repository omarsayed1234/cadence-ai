<div align="center">

# Cadence

### Interview intelligence. Practice with purpose.

**v0.1.0-alpha · Work in Progress**

A local-first interview practice application with CV-aware questions, adaptive follow-ups, configurable AI providers, and evidence-based coaching reports.

Developed by **Omar Sayed Aly**.

[Features](#features) · [Quick start](#quick-start) · [Architecture](#architecture) · [Limitations](docs/KNOWN_LIMITATIONS.md) · [Roadmap](ROADMAP.md)

</div>

![Cadence interview setup: desktop view](docs/screenshots/01-setup.png)

> **Portfolio alpha:** Active development, with no production-readiness or hiring-assessment claim. The synthetic demo runs without an API key. Real-model verification is partial; see [verification](docs/VERIFICATION.md).

## Why Cadence

Cadence brings interview preparation into one workflow: review your professional context, practice relevant questions, clarify your reasoning through follow-ups, and revisit your exact answers alongside targeted feedback. It supports independent text practice and optional voice and camera tools while retaining the existing Cadence visual identity.

## Features

| Area | Available in this alpha |
| --- | --- |
| Interview setup | Target role, job description, experience, English/Arabic, difficulty, category mix, question count, duration target and bounded follow-ups |
| CV and job understanding | Local PDF/DOCX/TXT extraction, source-linked facts, required/preferred job criteria and review before remote processing |
| Personalized practice | Reviewed projects and competencies inform questions; empty context is explicitly generic |
| Adaptive conversation | Follow-ups use the submitted answer; skip and recovery controls preserve session progress |
| AI settings | Gemini and OpenAI-compatible adapters; task overrides, connection tests, pacing, timeouts and explicit fallback configuration |
| Answer review | Seven rubric dimensions, rationale, answer excerpts, correct concepts, misconceptions, missing concepts and uncertainty |
| Optional media | Camera preview, microphone selection, recording/playback, browser speech recognition/synthesis and optional local Whisper integration |
| Results | Topic/category/difficulty views, answer outcomes, partial-report recovery and a structured seven-day study plan |
| Exports | PDF, JSON and transcript; Arabic-aware PDF layout, original answers and explicit unavailable scores |
| Demo | Clearly labeled synthetic fixtures requiring no external model calls |

Synthetic demo scores are fixed fixtures and **do not assess answer quality**. Optional expression predictions are experimental, disabled by default, and never influence answer scores.

## Screenshots

These are real captures of the existing application in synthetic demo mode. They contain no private CV, submitted interview responses or provider credentials.

<details>
<summary>AI settings</summary>

![Configurable AI settings in synthetic demo mode; API key is empty](docs/screenshots/02-ai-settings.png)

</details>

<details>
<summary>Responsive mobile setup</summary>

<img src="docs/screenshots/10-mobile-setup.png" alt="Cadence mobile interview setup" width="360" />

</details>

## Technology stack

| Layer | Technologies |
| --- | --- |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4, Motion, Recharts, Lucide |
| Backend | Python, FastAPI, Pydantic, Uvicorn, HTTPX |
| Documents and reports | PyMuPDF, python-docx, ReportLab, arabic-reshaper, python-bidi |
| Browser media | MediaDevices, MediaRecorder, optional Web Speech APIs |
| Optional local adapters | faster-whisper; OpenCV/PyTorch/Ultralytics integration, with separately authorized weights |
| Verification | pytest, Vitest, Playwright, TypeScript and production builds |
| Packaging | Python/npm lock files, Dockerfiles, Compose and Windows startup scripts |

Exact versions are recorded in [requirements.lock](backend/requirements.lock) and [package-lock.json](frontend/package-lock.json). Optional adapters are separate dependencies; no model weights are redistributed.

## Architecture

```mermaid
flowchart LR
    UI[Next.js / React] -->|same-origin /api| Proxy[Next.js API proxy]
    Proxy --> API[FastAPI]
    UI --> Media[Optional browser media and speech]
    API --> State[Temporary session memory]
    API --> Local[Local CV extraction and source validation]
    API --> Provider[Validated provider adapter]
    Provider --> LLM[User-selected remote or loopback model]
    API --> Rubric[Validated evaluations and scoring]
    Rubric --> Reports[Dashboard / PDF / JSON / transcript]
    API --> Optional[Optional local speech and expression adapters]
```

The browser uses a same-origin proxy; `CADENCE_BACKEND_URL` is server-only. Sessions and masked provider credentials are held in temporary backend memory, with no account system or database. Restarting the backend clears sessions. Camera frames are sent only to the local backend when optional analysis is enabled. See [privacy and security](SECURITY.md) for the precise boundaries and external-provider caveats.

## Quick start

Use **Python 3.12+** and **Node.js 22+**. Local release checks used Python 3.12 and Node 24 on Windows. Linux/Docker support is configured, but a fresh Docker image was not verified for this portfolio release.

```bash
git clone https://github.com/omarsayed1234/cadence-ai.git
cd cadence-ai
python -m venv .venv
```

Activate the environment:

```powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
```

```bash
# macOS / Linux
source .venv/bin/activate
```

Install the locked dependencies and build:

```bash
python -m pip install -r backend/requirements.txt
cd frontend
npm ci
npm run build
cd ..
```

Copy the safe defaults:

```powershell
# Windows
Copy-Item .env.example .env
```

```bash
# macOS / Linux
cp .env.example .env
```

On Windows, start both services with readiness checks:

```powershell
.\scripts\start-cadence.ps1 -Mode production
```

For a later rebuild/restart, save any needed exports first: a backend restart clears sessions.

```powershell
.\scripts\start-cadence.ps1 -Mode production -Rebuild -Restart
```

Alternatively, run these in separate terminals from the repository root with the virtual environment activated:

```bash
# Terminal 1
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --env-file .env --no-access-log
```

```bash
# Terminal 2
cd frontend
npm run start -- --hostname 127.0.0.1 --port 3000
```

Open [Cadence](http://127.0.0.1:3000). Backend health is at [port 8000](http://127.0.0.1:8000/health); the API reference is at [the docs route](http://127.0.0.1:8000/docs).

Docker is an optional alternative: `docker compose up --build`. Both published ports bind to loopback by default. No weights, credentials or user documents are bundled.

## Configuration

The default [.env.example](.env.example) selects synthetic demo mode:

```dotenv
LLM_PROVIDER=demo
LLM_MODEL=synthetic-coach-v1
LLM_BASE_URL=
LLM_API_KEY=
ALLOW_LOCAL_PROVIDERS=false
FRONTEND_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
CADENCE_BACKEND_URL=http://127.0.0.1:8000
ENABLE_EXPRESSION_MODEL=false
NEXT_TELEMETRY_DISABLED=1
```

For real practice, open **AI settings**, choose a provider, supply a model ID and temporary key, then test the connection. Separate task configurations can be set for understanding, generation, follow-ups and evaluation. Keys entered in the UI are kept in temporary session memory and excluded from exports and browser storage. Clearing the session or restarting the backend removes them.

| Adapter | Example endpoint | Notes |
| --- | --- | --- |
| Gemini | `https://generativelanguage.googleapis.com/v1beta` | Use a model available to your account; schema/thinking support depends on the model |
| OpenAI / compatible | `https://api.openai.com/v1` | Chat-completions-compatible endpoint and supported JSON settings required |
| OpenRouter | `https://openrouter.ai/api/v1` | Requires your provider key and model ID |
| Groq | `https://api.groq.com/openai/v1` | Model availability and quota depend on the account |
| Ollama | `http://127.0.0.1:11434/v1` | Requires `ALLOW_LOCAL_PROVIDERS=true` and an already running compatible local model |

Provider configuration is implemented for these adapters; this alpha does not claim live verification of every provider/model combination. Real calls consume your provider quota. Cadence does not enable billing. Never put credentials in source code, screenshots, `NEXT_PUBLIC_*` variables or committed environment files. Values in configuration examples are intentionally blank.

**CV consent:** uploads are parsed locally first. Review the extracted facts before explicitly consenting to remote CV/job text processing. Redaction reduces exposed contact details but does not guarantee anonymity. The selected provider receives the reviewed text and submitted answers for relevant tasks.

**Arabic PDF fonts:** Windows Arial or Linux DejaVu fonts are detected when available. Otherwise set `PDF_FONT_REGULAR` and `PDF_FONT_BOLD` to suitable local Unicode TrueType fonts. Font files are not included.

**Optional models:** see [models/README.md](models/README.md) and the separate speech/vision requirements. Do not enable optional expression inference without independently authorized compatible weights. No automatic model downloads occur.

## Verification

The release preparation runs the existing backend/unit/browser suites, TypeScript and a production build without additional live LLM calls. Commands and results are in [docs/VERIFICATION.md](docs/VERIFICATION.md). CI repeats these checks. The alpha release workflow creates the prerelease only after the backend and frontend jobs pass.

## Known limitations

This is a single-process local application, without durable sessions, authentication, a database or multi-worker coordination. It is unsuitable for an untrusted public server in its current state. Browser speech and real device behavior vary. Scanned CVs need searchable text when OCR is unavailable. Full live acceptance remains incomplete after provider service-unavailable errors; generated feedback can be wrong. See [the complete limitations](docs/KNOWN_LIMITATIONS.md).

## Roadmap and project status

Development will continue after this temporary portfolio release. The [roadmap](ROADMAP.md) prioritizes broader live evaluation, real-device checks, document/report edge cases and deployment hardening. The current release intentionally preserves the existing application and UI.

## Licensing and attribution

This repository is public for portfolio review. **No blanket open-source license is granted in this alpha.** Legacy provenance and optional model/dataset permissions remain under review. Dependencies retain their respective licenses; PyMuPDF and optional Ultralytics components require particular attention to their AGPL/commercial terms. No proprietary weights, fonts, datasets, private documents or original archives are included. See [LICENSING.md](LICENSING.md).

**Developer:** Omar Sayed Aly · [GitHub](https://github.com/omarsayed1234)
