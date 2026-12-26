# Crosswire Parley — Chapter 1: The Broker

A chapter-driven, deterministic psychological-negotiation engine for real-time Voice-First NPCs built with **Clean Architecture (Hexagonal / Ports & Adapters)** on **Twilio ConversationRelay + FastAPI + LiteLLM + SQLite WAL + React/Vite**.

Adding a new playable NPC encounter (**Chapter 2+**) requires **zero code changes**—drop a validated JSON file into [`chapters/`](chapters/README.md).

---

## Architecture (Inward-Only Dependency Rule)

```text
  [ interfaces/ ]  ──▶  [ application/ ]  ──▶  [ domain/ ]
   (FastAPI HTTP,        (Orchestration,        (Pure Python + Pydantic:
    Twilio WS,            Ports/Protocols,       Psych math, Tactic tree,
    UI WS, CLI)           Barge-in, Timers)      Sanitizer, Verifier)
        │                       ▲
        ▼                       │ implements
  [ bootstrap/ ] ──▶  [ infrastructure/ ]
  (Composition Root)   (SQLite WAL, LiteLLM,
                        Twilio Sig/TwiML, JSON loader)
```

- **`domain/`** has **zero** imports from `fastapi`, `twilio`, `litellm`, or `aiosqlite`.
- **`application/`** depends only on `domain/` and `typing.Protocol` ports in `application/ports/`.
- **`infrastructure/`** implements those ports (`SQLite*Repo`, `LiteLLMGateway`, `JsonChapterCatalog`, `WebSocketRelaySink`, `TwilioTokenIssuer`).
- **`interfaces/`** contains thin HTTP/WebSocket controllers and the local CLI simulator reusing the exact same `TurnOrchestrator`.
- **`bootstrap/container.py`** is the single Composition Root wiring everything once on startup.

---

## 10-Second Local Verification Guide

1. **Run all Tier-1 unit & integration tests** (no external Twilio or LLM calls required):

   ```bash
   cd backend
   python -m venv .venv && . .venv/Scripts/activate   # or source .venv/bin/activate
   pip install -e ".[dev]"
   pytest -v
   ruff check src tests
   ```

2. **Run the 5 automated red-team adversarial personas** (deterministic offline mode, or live LiteLLM with an API key / local Ollama):

   ```bash
   python -m app.interfaces.cli.harness --offline --adversarial
   ```

3. **Run an interactive voice-script call in your terminal**:

   ```bash
   python -m app.interfaces.cli.harness --chapter the_broker --difficulty HELL --offline
   ```

---

## Local Server & Companion UI

```bash
# Terminal 1 — FastAPI backend (http://localhost:8000)
cd backend
uvicorn app.main:app --reload --port 8000

# Terminal 2 — React + Vite Companion UI (http://localhost:5173)
cd frontend
npm install
npm run dev
```

Copy `.env.example` to `.env` and populate `TWILIO_*` + `GEMINI_API_KEY` (or `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`) for live Browser Voice JS SDK or US PSTN calls.

---

## Docker Deployment

```bash
cp .env.example .env
docker compose up --build
```

- Multi-stage [`Dockerfile`](Dockerfile) builds `frontend/` with Node 20 and serves the compiled SPA from FastAPI at `http://localhost:8000`.
- [`docker-compose.yml`](docker-compose.yml) mounts a persistent `/data/broker.db` SQLite WAL volume so usage circuit-breakers and returning-caller memory survive restarts.
- Set `ENVIRONMENT=production` and `PUBLIC_HOST=<your-domain>` before exposing publicly so `X-Twilio-Signature` validation is enforced on `/twiml`, `/voice`, `/twilio/call-status`, `/twilio/usage-trigger`, and `/ws/relay`.

---

## Documentation

- **[Documentation Hub](docs/README.md)**
- **[Architecture](docs/architecture/README.md)** — [Overview](docs/architecture/overview.md), [Repository Map](docs/architecture/repo_map.md), [Runtime & Data Model](docs/architecture/runtime_and_data.md)
- **[How-To Guides](docs/how-to/README.md)** — [Configuration (Local & Online)](docs/how-to/configuration.md), [Playing & Strategy](docs/how-to/playing_and_strategy.md), [Local Development](docs/how-to/local_development.md), [Authoring Chapters](docs/how-to/authoring_chapters.md), [Deployment & Twilio](docs/how-to/deployment_and_twilio.md)

### Specs

- [`docs/specs/00_chapter_addendum.md`](docs/specs/00_chapter_addendum.md) — `ChapterProfile` contract & cross-doc reconciliation
- [`docs/specs/01_twilio_economics.md`](docs/specs/01_twilio_economics.md) — Telephony routing, FinOps guardrails & usage triggers
- [`docs/specs/02_psych_mechanics.md`](docs/specs/02_psych_mechanics.md) — State vector, Voss/Kirschner/Cialdini math, tactic tree
- [`docs/specs/03_voice_and_relay_spec.md`](docs/specs/03_voice_and_relay_spec.md) — ConversationRelay TwiML, WS frames, sanitizer, barge-in
- [`docs/specs/04_sdd_architecture.md`](docs/specs/04_sdd_architecture.md) — Stack & endpoint contracts
- [`docs/specs/05_test_and_hardening.md`](docs/specs/05_test_and_hardening.md) — 3-tier QA gates & red-team matrix
- [`docs/specs/06_submission_and_demo.md`](docs/specs/06_submission_and_demo.md) — Devpost submission & demo script
