# Local Development & Testing

Tier-1 tests run locally with no Twilio dependencies, and `--offline` CLI runs require no LLM calls. See [Configuring Local & Online Services](configuration.md) for Ollama and cloud provider setup. Linux container builds live in [`Dockerfile`](../../Dockerfile).

## 1. Prerequisites

- Python 3.11+ (tested on 3.11 and 3.12; on Windows use `python`, not `python3`)
- Node.js 20+ and `npm`
- Optional for live LLM calls: `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or a running Ollama instance (`ollama serve`)

## 2. Backend Setup (PowerShell)

For a one-command Windows launch that checks prerequisites, copies `.env.example` if missing, installs dependencies, and starts both servers:

```powershell
.\start.ps1 -OpenBrowser
```

Manual setup:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[dev]"
```

Copy `.env.example` to `.env` at the repo root (`Copy-Item .env.example .env`) if you plan to test live LLMs or Twilio. Start the server single-worker (`--workers 1` is required because `SessionRegistry`, `UIHub`, and rate limiters live in process memory):

```powershell
uvicorn app.main:app --reload --port 8000
```

Restart `uvicorn` completely after editing `.env`, because `--reload` watches Python files only.

Verify readiness:

```powershell
Invoke-RestMethod http://localhost:8000/health
Invoke-RestMethod http://localhost:8000/api/chapters
```

## 3. Frontend Setup & Checks (PowerShell)

```powershell
cd frontend
npm install
npm run dev
```

Vite runs on `http://localhost:5173` and proxies `/token`, `/api`, `/twiml`, `/health`, and `/ws` to `http://localhost:8000` (override with `BROKER_BACKEND_URL`).

Run typecheck, Vitest component/hook tests (7 files, 27 tests), and the production build:

```powershell
npm run typecheck
npm test
npm run build
```

## 4. Backend Tier-1 Suite & Static Checks (PowerShell)

From `backend/` with `.\.venv\Scripts\activate` active (14 test files):

```powershell
pytest -v tests
pytest -v tests/unit    # pure unit tests, zero DB/HTTP/Twilio/LLM imports
ruff check src tests
mypy
```

Coverage by layer:
- `tests/unit/domain/test_psych_engine.py` includes an AST scan asserting that `domain/` and `application/` never import `fastapi`, `starlette`, `twilio`, `litellm`, or `aiosqlite`.
- `tests/unit/domain/` covers graded deltas, typed memory, utility tactic selection, VOI tables (`meridian_clearing` / `09 Meridian`, `ghost_manifest` / `14 Ghost Manifest`), FX parsing and ASR stutters, cheap-talk bluff lock, two-pillar win gate, `<650`-token fast prompt budget, name sanitization, trust deltas, contraction-aware banned phrases, and `rapidfuzz` `>= 85%` verification.
- `tests/unit/application/` covers barge-in truncation, stale evaluator guards, `AuctionTimer` / `IdleSilenceWatcher`, and cross-chapter FinOps caps.
- `tests/integration/` covers SQLite WAL pragmas and `v1–v3 -> v5` additive migrations (`test_v3_to_v4_migration_adds_memory_columns_and_relationships`), custom story and caller memory isolation, `POST /api/deal/stage-escrow` (`400`/`401`, `SHORTFALL` PIN masking, idempotent replay), Twilio HTTP `403` / WS `1008` signature gates, and `/ws/relay` + authenticated `/ws/ui/{caller_id}` flows.

## 5. Local CLI Simulator & Red-Team Harness (PowerShell)

The CLI harness reuses `AppContainer` and `TurnOrchestrator`, swapping only `WebSocketRelaySink` for `TerminalRelaySink`. Note that `harness.py` does not wire `relationship_repo`, so CLI calls skip `caller_relationships` persistence.

Interactive offline call:

```powershell
cd backend
.\.venv\Scripts\activate
$env:PYTHONPATH="src"; python -m app.interfaces.cli.harness --chapter the_broker --difficulty HELL --offline
```

Automated 8-scenario adversarial suite (`A` through `H`):

```powershell
$env:PYTHONPATH="src"; python -m app.interfaces.cli.harness --offline --adversarial
```

Useful flags:
- `--chapter <id>`: load any JSON chapter from `chapters/`.
- `--difficulty EASY|MEDIUM|HARD|HELL`: pick the starting tier.
- `--caller-id <id>`: reuse a caller ID across runs to inspect SQLite case memory.
- `--turn-seconds <int>`: simulated auction seconds burned per turn (default `15`).
- `--max-turns <int>`: cap turns per interactive run (default `8`).
- `--db <path>`: use a throwaway SQLite file instead of `SQLITE_PATH`.
