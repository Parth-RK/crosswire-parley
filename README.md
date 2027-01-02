# Crosswire Parley

A chapter-driven psychological-negotiation engine for real-time voice NPCs, built with Twilio ConversationRelay, FastAPI, LiteLLM, SQLite WAL, and React/Vite using hexagonal architecture (ports and adapters).

New playable encounters are validated JSON files in [`chapters/`](chapters/README.md).

## Included Chapters

| Chapter | File | Version | Preset Stories |
| :--- | :--- | :---: | :--- |
| Chapter 1: The Broker | [`chapters/the_broker.json`](chapters/the_broker.json) | `1.5` | `09 Meridian` (24 leads, `$14M` exposure, `$400k` market price), `14 Ghost Manifest` (20 leads, `$6M` exposure, `$180k` market price) |

## What It Does

- Bounded perceive-then-speak loop: a slow JSON evaluator scores move quality, credibility, hesitation, evasion, ASR clarity, and factual conflicts (waiting up to `550ms`, or `1200ms` near terminal states) before the fast persona model speaks.
- Separate chapter (*who*) and story (*what*): switch between a chapter's preset plots or generate a 24-hour caller-scoped custom plot via `POST /api/custom-story`.
- VOI deal desk and escrow verification: prices come from expected value of sample information (EVSI). Unverified payment claims are blocked in Python. Winning requires meeting the compliance threshold and completing escrow verification (`POST /api/deal/stage-escrow` plus the 4-digit PIN spoken aloud or sent as DTMF `#PIN#`).
- Persistent relationship and identity memory: callers earn trust stages (`BURNED` to `INNER_CIRCLE`), give a burner name the NPC remembers across preset jobs, and hear recency-aware callbacks. Rotating identity resets memory while keeping the caller's daily FinOps quota intact.

## Architecture (Inward-Only Dependencies)

```text
  [ interfaces/ ]  ──▶  [ application/ ]  ──▶  [ domain/ ]
   (FastAPI HTTP,        (Orchestration,        (Pure Python + Pydantic:
    Twilio WS,            Ports/Protocols,       Psych math, VOI economy,
    UI WS, CLI)           Barge-in, Timers)      Identity, Sanitizer, Verifier)
        │                       ▲
        ▼                       │ implements
  [ bootstrap/ ] ──▶  [ infrastructure/ ]
  (Composition Root)   (SQLite WAL v5, LiteLLM,
                        Twilio Sig/TwiML, JSON loader)
```

- `domain/` and `application/` have zero imports from `fastapi`, `starlette`, `twilio`, `litellm`, or `aiosqlite` (enforced by an AST test in `backend/tests/unit/domain/test_psych_engine.py`).
- `application/` depends only on `domain/` and `typing.Protocol` ports in `application/ports/`.
- `infrastructure/` implements those ports (SQLite WAL v5 with 7 tables, LiteLLM, JSON chapter catalog, Twilio signing/TwiML/WebSockets, telemetry/rate limits/HMAC tokens).
- `interfaces/` holds thin HTTP/WebSocket handlers and the local CLI simulator, all sharing `TurnOrchestrator`.
- `bootstrap/container.py` wires the runtime once at startup.

## Quick Verification (PowerShell)

1. Run backend tests, lint, and type checks (no Twilio or LLM calls needed):

   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\activate
   pip install -e ".[dev]"
   pytest -v
   ruff check src tests
   mypy
   ```

2. Run frontend typecheck, tests, and build:

   ```powershell
   cd frontend
   npm install
   npm run typecheck
   npm test
   npm run build
   ```

3. Run the 8 automated red-team scenarios (`A` through `H`) offline (drop `--offline` to use a configured LLM key or local Ollama):

   ```powershell
   cd backend
   $env:PYTHONPATH="src"; python -m app.interfaces.cli.harness --offline --adversarial
   ```

4. Run an interactive CLI call:

   ```powershell
   cd backend
   $env:PYTHONPATH="src"; python -m app.interfaces.cli.harness --chapter the_broker --difficulty HELL --offline
   ```

## Local Server & Companion UI (PowerShell)

For a one-command Windows startup that checks prerequisites, copies `.env.example` if needed, installs missing dependencies, and launches both servers:

```powershell
.\start.ps1 -OpenBrowser
```

To run each process manually in separate terminals:

```powershell
# Terminal 1: FastAPI backend (http://localhost:8000, keep --workers 1)
cd backend
.\.venv\Scripts\activate
uvicorn app.main:app --reload --port 8000

# Terminal 2: React + Vite Companion UI (http://localhost:5173)
cd frontend
npm install
npm run dev

# Terminal 3: Public tunnel for Twilio webhooks and ConversationRelay WS
ngrok http 8000
```

Copy `.env.example` to `.env` and fill in `TWILIO_*` plus `GEMINI_API_KEY` (or `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or a manually started local Ollama server). Set `PUBLIC_HOST` to the bare ngrok hostname (no `https://`) and point your TwiML App's Voice Request URL to `https://<PUBLIC_HOST>/twiml` (`POST`). Fully restart `uvicorn` after editing `.env`, since `--reload` watches Python files only.

## Docker Deployment (Linux / Containers)

```powershell
Copy-Item .env.example .env
docker compose up --build
```

- [`Dockerfile`](Dockerfile) builds `frontend/` with Node 20 and serves the compiled SPA from FastAPI on port `8000` (Python 3.11-slim, `--workers 1`).
- [`docker-compose.yml`](docker-compose.yml) mounts the `broker-data` volume at `/data` so `/data/broker.db` keeps FinOps circuit-breakers, relationship memory, custom stories, and escrow audit rows across restarts.
- Set `ENVIRONMENT=production`, `PUBLIC_HOST=<your-domain>`, and `UI_TOKEN_SECRET` before exposing publicly so Twilio signature validation runs on HTTP webhooks and `/ws/relay`.

## Documentation

- [Documentation Hub](docs/README.md)
- [Architecture](docs/architecture/README.md): [Overview](docs/architecture/overview.md), [Repository Map](docs/architecture/repo_map.md), [Runtime & Data Model](docs/architecture/runtime_and_data.md)
- [How-To Guides](docs/how-to/README.md): [Configuration](docs/how-to/configuration.md), [Playing & Strategy](docs/how-to/playing_and_strategy.md), [Local Development](docs/how-to/local_development.md), [Authoring Chapters](docs/how-to/authoring_chapters.md), [Deployment & Twilio Production Setup](docs/how-to/deployment_and_twilio.md)
- [Method & Contract Specs](docs/specs/00_chapter_addendum.md): `00` addendum through `05` test and hardening method specs (chapter-agnostic contracts and rules)

<!-- #portfolio8 -->
