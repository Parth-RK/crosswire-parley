# Crosswire Parley

A chapter-driven psychological-negotiation engine for real-time voice NPCs, built on **Twilio ConversationRelay**, **FastAPI**, **LiteLLM**, **SQLite WAL**, and **React/Vite** using Clean Architecture (Hexagonal / Ports & Adapters). #portfolio8

New playable encounters are validated JSON files in [`chapters/`](chapters/README.md).

## Included Chapters

| Chapter | File | Version | Preset Stories |
| :--- | :--- | :---: | :--- |
| **Chapter 1: The Broker** | [`chapters/the_broker.json`](chapters/the_broker.json) | `v1.5` | `09 Meridian` (24 leads, `$14M` exposure → `$400k` market price), `14 Ghost Manifest` (20 leads, `$6M` exposure → `$180k` market price) |

## What It Does

- **Bounded perceive-then-speak loop:** A Slow JSON evaluator scores move quality, credibility, hesitation, evasion, ASR clarity, and factual conflicts (waiting up to `550ms`, or `1200ms` near terminal) before the Fast persona LLM speaks.
- **Separate Chapter (*who*) and Story (*what*):** Switch between a chapter's curated preset plots or generate a 24h caller-scoped custom plot via `POST /api/custom-story`.
- **VOI deal desk & escrow verification:** Prices derive from Expected Value of Sample Information (EVSI). Cheap-talk payment claims are blocked in Python; winning requires both cleared trust *and* verified escrow (`POST /api/deal/stage-escrow` + 4-digit PIN spoken or DTMF `#PIN#`).
- **Persistent relationship & identity memory:** Earn trust stages (`BURNED` to `INNER_CIRCLE`), give a burner name the NPC remembers across preset jobs, and get recency-aware callbacks. Rotating identity resets memory while keeping your daily FinOps quota intact.

## Architecture (Inward-Only Dependency Rule)

```text
  [ interfaces/ ]  ──▶  [ application/ ]  ──▶  [ domain/ ]
   (FastAPI HTTP,        (Orchestration,        (Pure Python + Pydantic:
    Twilio WS,            Ports/Protocols,       Psych math, VOI economy,
    UI WS, CLI)           Barge-in, Timers)      Identity, Sanitizer, Verifier)
        │                       ▲
        ▼                       │ implements
  [ bootstrap/ ] ──▶  [ infrastructure/ ]
  (Composition Root)   (SQLite WAL, LiteLLM,
                        Twilio Sig/TwiML, JSON loader)
```

- `domain/` has zero imports from `fastapi`, `twilio`, `litellm`, or `aiosqlite`.
- `application/` depends only on `domain/` and `typing.Protocol` ports in `application/ports/`.
- `infrastructure/` implements those ports (SQLite WAL v5, LiteLLM, JSON chapter catalog, Twilio signing/TwiML/WS).
- `interfaces/` holds thin HTTP/WebSocket handlers and the local CLI simulator sharing the same `TurnOrchestrator`.
- `bootstrap/container.py` wires the entire runtime once on startup.

## Quick Verification

1. **Run backend tests, lint, and type checks** (no Twilio or LLM calls needed):

   ```bash
   cd backend
   python -m venv .venv && . .venv/Scripts/activate   # macOS/Linux: source .venv/bin/activate
   pip install -e ".[dev]"
   pytest -v
   ruff check src tests
   mypy
   ```

2. **Run frontend typecheck, tests, and build:**

   ```bash
   cd frontend
   npm install
   npm run typecheck
   npm test
   npm run build
   ```

3. **Run the 8 automated red-team scenarios (A–H)** offline (or drop `--offline` with a live API key / running Ollama instance):

   ```powershell
   # PowerShell (from backend/)
   $env:PYTHONPATH="src"; python -m app.interfaces.cli.harness --offline --adversarial
   ```

4. **Run an interactive CLI call:**

   ```powershell
   $env:PYTHONPATH="src"; python -m app.interfaces.cli.harness --chapter the_broker --difficulty HELL --offline
   ```

## Local Server & Companion UI

```bash
# Terminal 1 — FastAPI backend (http://localhost:8000, keep --workers 1)
cd backend
uvicorn app.main:app --reload --port 8000

# Terminal 2 — React + Vite Companion UI (http://localhost:5173)
cd frontend
npm install
npm run dev

# Terminal 3 — Public tunnel for Twilio webhooks & ConversationRelay WS
ngrok http 8000
```

Copy `.env.example` to `.env` and set `TWILIO_*` plus `GEMINI_API_KEY` (or `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`, or a manually started local Ollama server). Set `PUBLIC_HOST` to the bare ngrok hostname (no `https://`) and point your TwiML App's Voice Request URL to `https://<PUBLIC_HOST>/twiml` (`POST`). Fully restart `uvicorn` after editing `.env` because `--reload` watches Python files only.

## Docker Deployment

```bash
cp .env.example .env
docker compose up --build
```

- [`Dockerfile`](Dockerfile) builds `frontend/` with Node 20 and serves the compiled SPA from FastAPI at `http://localhost:8000`.
- [`docker-compose.yml`](docker-compose.yml) mounts `/data/broker.db` so FinOps circuit-breakers, relationship memory, custom stories, and escrow audit rows survive restarts.
- Set `ENVIRONMENT=production`, `PUBLIC_HOST=<your-domain>`, and `UI_TOKEN_SECRET` before exposing publicly so Twilio signature validation is enforced on HTTP webhooks and `/ws/relay`.

## Documentation

- **[Documentation Hub](docs/README.md)**
- **[Architecture](docs/architecture/README.md)** — [Overview](docs/architecture/overview.md), [Repository Map](docs/architecture/repo_map.md), [Runtime & Data Model](docs/architecture/runtime_and_data.md)
- **[How-To Guides](docs/how-to/README.md)** — [Configuration (Local & Online)](docs/how-to/configuration.md), [Playing & Strategy](docs/how-to/playing_and_strategy.md), [Local Development](docs/how-to/local_development.md), [Authoring Chapters](docs/how-to/authoring_chapters.md), [Deployment & Twilio](docs/how-to/deployment_and_twilio.md)

### Historical Baseline Specs (v1.0)

`docs/specs/` preserves the original locked v1.0 specifications (`00` addendum through `06` submission script). For current behavior, use `docs/architecture/` and `docs/how-to/`.
