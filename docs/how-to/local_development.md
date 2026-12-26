# Local Development & Testing

Everything in Tier 1 runs completely locally with no external Twilio dependencies—and `--offline` mode runs without external LLM API calls as well. See [Configuring Local & Online Services](configuration.md) for local Ollama setup vs cloud service wiring.

---

## 1. Prerequisites

- **Python 3.11+** (tested on 3.11 & 3.12)
- **Node.js 20+** and `npm`
- Optional for live LLM calls: `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or local `ollama/...`

---

## 2. Backend Setup

```bash
cd backend
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -e ".[dev]"
```

Configure environment variables from the repo root if testing live LLMs or Twilio:

```bash
cp .env.example .env
```

Start the FastAPI backend:

```bash
uvicorn app.main:app --reload --port 8000
```

Verify readiness:

```bash
curl http://localhost:8000/health
curl http://localhost:8000/api/chapters
```

---

## 3. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Vite runs on `http://localhost:5173` and proxies `/token`, `/api`, `/twiml`, `/health`, and `/ws` to `http://localhost:8000` (override target via `BROKER_BACKEND_URL`).

Production typecheck + bundle:

```bash
npm run build
```

---

## 4. Tier-1 Automated Test Suite & Static Checks

Run all unit and integration tests from `backend/`:

```bash
pytest -v tests
```

Run only pure unit tests (zero DB, HTTP, Twilio, or LLM imports; completes in `<1s`):

```bash
pytest -v tests/unit
```

Run static type checking and linting:

```bash
mypy src
ruff check src tests
```

### What the Suite Enforces

- **Layer Purity (`tests/unit/domain/test_psych_engine.py`):** AST scan asserting `domain/` and `application/` never import `fastapi`, `starlette`, `twilio`, `litellm`, or `aiosqlite`.
- **State Math & Tactic Tree (`tests/unit/domain/`):** Multipliers, passive decay, `[0.0, 1.0]` clamping, contradiction traps, non-repetition, terminal priority order, streaming sanitizer, and `rapidfuzz` `>= 85%` verification.
- **Orchestration (`tests/unit/application/`):** Mid-stream barge-in history truncation, stale Slow-evaluator guard (`eval_turn < turn_count - 1`), `AuctionTimer` / `IdleSilenceWatcher`, and cross-chapter FinOps caps.
- **Adapters & Transport (`tests/integration/`):** SQLite WAL pragmas, UTC daily reset, chapter memory isolation, persistent kill-switch flag, `X-Twilio-Signature` HTTP `403` / WS `1008` rejection, and `/ws/relay` ↔ `/ws/ui/{caller_id}` roundtrips.

---

## 5. Local CLI Simulator & Red-Team Harness (Offline / Local)

The CLI harness reuses the exact same `AppContainer` and `TurnOrchestrator` as `/ws/relay`, swapping only `WebSocketRelaySink` for `TerminalRelaySink`.

Interactive offline call:

```bash
cd backend
python -m app.interfaces.cli.harness --chapter the_broker --difficulty HELL --offline
```

Automated 5-persona adversarial red-team suite (offline deterministic evaluator, or omit `--offline` when an LLM API key is configured in `.env` to test real model compliance & JSON stability):

```bash
python -m app.interfaces.cli.harness --offline --adversarial
```

Useful flags:
- `--chapter <id>`: Load any JSON chapter from `/chapters`.
- `--difficulty EASY|MEDIUM|HARD|HELL`: Select starting tier.
- `--caller-id <id>`: Reuse a caller ID across runs to test SQLite returning-caller memory.
- `--turn-seconds <int>`: Simulated auction seconds burned per turn (default `15`).
- `--db <path>`: Point to a throwaway SQLite file instead of `SQLITE_PATH`.
