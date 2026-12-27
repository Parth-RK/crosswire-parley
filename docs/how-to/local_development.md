# Local Development & Testing

Tier-1 tests run locally with no Twilio dependencies, and `--offline` CLI runs require no LLM calls. See [Configuring Local & Online Services](configuration.md) for Ollama and cloud provider setup.

## 1. Prerequisites

- **Python 3.11+** (tested on 3.11 and 3.12; on Windows use `python`, not `python3`)
- **Node.js 20+** and `npm`
- Optional for live LLM calls: `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or a running Ollama instance (`ollama serve`)

## 2. Backend Setup

```powershell
cd backend
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
# source .venv/bin/activate

pip install -e ".[dev]"
```

Copy `.env.example` to `.env` at the repo root if you plan to test live LLMs or Twilio. Start the server single-worker (`--workers 1` is required because `SessionRegistry` and `UIHub` live in process memory):

```bash
uvicorn app.main:app --reload --port 8000
```

Restart `uvicorn` completely after editing `.env` because `--reload` only watches Python files.

Verify readiness:

```bash
curl http://localhost:8000/health
curl http://localhost:8000/api/chapters
```

## 3. Frontend Setup & Checks

```bash
cd frontend
npm install
npm run dev
```

Vite runs on `http://localhost:5173` and proxies `/token`, `/api`, `/twiml`, `/voice`, `/twilio`, `/health`, and `/ws` to `http://localhost:8000` (override with `BROKER_BACKEND_URL`).

Run typecheck, Vitest component/hook tests, and production bundle:

```bash
npm run typecheck
npm test
npm run build
```

## 4. Backend Tier-1 Suite & Static Checks

From `backend/`:

```bash
pytest -v tests
pytest -v tests/unit    # pure unit tests, zero DB/HTTP/Twilio/LLM imports
ruff check src tests
mypy
```

What the suite covers:
- **Layer purity (`tests/unit/domain/test_psych_engine.py`):** AST scan ensuring `domain/` and `application/` never import `fastapi`, `starlette`, `twilio`, `litellm`, or `aiosqlite`.
- **State math, VOI economics & identity (`tests/unit/domain/`):** Graded deltas, typed memory, utility tactic selection, VOI tables (`meridian_clearing`, `ghost_manifest`), FX parsing and ASR stutters, cheap-talk bluff lock, two-pillar win gate, `<450`-word Fast prompt budget, name sanitization, trust deltas, contraction-aware banned phrases, and `rapidfuzz` `>= 85%` verification.
- **Orchestration (`tests/unit/application/`):** Barge-in truncation, stale evaluator guard, `AuctionTimer` / `IdleSilenceWatcher`, and cross-chapter FinOps caps.
- **Adapters, routes & escrow (`tests/integration/`):** SQLite WAL pragmas and v1→v5 migrations, custom story and caller memory isolation, `POST /api/deal/stage-escrow` (`400`/`401`, `SHORTFALL` PIN masking, idempotent replay), Twilio HTTP `403` / WS `1008` signature gates, and `/ws/relay` ↔ `/ws/ui/{caller_id}` auth token enforcement.

## 5. Local CLI Simulator & Red-Team Harness

The CLI harness reuses `AppContainer` and `TurnOrchestrator`, swapping only `WebSocketRelaySink` for `TerminalRelaySink`.

Interactive offline call:

```powershell
cd backend
$env:PYTHONPATH="src"; python -m app.interfaces.cli.harness --chapter the_broker --difficulty HELL --offline
```

Automated 8-scenario adversarial suite (A–H):

```powershell
$env:PYTHONPATH="src"; python -m app.interfaces.cli.harness --offline --adversarial
```

Useful flags:
- `--chapter <id>`: Load any JSON chapter from `chapters/`.
- `--difficulty EASY|MEDIUM|HARD|HELL`: Pick starting tier.
- `--caller-id <id>`: Reuse a caller ID across runs to inspect SQLite memory and trust callbacks.
- `--turn-seconds <int>`: Simulated auction seconds burned per turn (default `15`).
- `--db <path>`: Use a throwaway SQLite file instead of `SQLITE_PATH`.
