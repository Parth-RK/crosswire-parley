# Architecture Overview

The Voice NPC Engine implements **Clean Architecture (Hexagonal / Ports & Adapters)** so that all deterministic psychological math, TTS sanitization, artifact verification, and turn orchestration can be tested in milliseconds with **zero** Twilio, LLM, FastAPI, or SQLite imports.

---

## 1. Dependency Rule (Inward-Only)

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

### Enforced Layer Boundaries

1. **`domain/` (`backend/src/app/domain/`):**
   - Pure Python, Pydantic v2 models, and `rapidfuzz` (in `verifier.py`).
   - Imports **nothing** from `fastapi`, `starlette`, `twilio`, `litellm`, or `aiosqlite`.
   - `psych_engine.apply_turn(state, evaluation, chapter)` and `psych_engine.tick(state, seconds)` are pure functions returning new `StateVector` instances.
   - Automatically verified by `test_domain_and_application_layers_have_zero_vendor_imports` via AST inspection.
2. **`application/` (`backend/src/app/application/`):**
   - Depends only on `domain/` and `typing.Protocol` interfaces defined in `application/ports/`:
     - `LLMGateway` (`stream_reply`, `evaluate_turn`)
     - `FinOpsRepo`, `MemoryRepo`, `SessionRepo`, `FlagRepo`
     - `ChapterCatalog` (`get`, `list_all`, `default_chapter`)
     - `RelaySink` (`send_text`, `end_call`, `close`) and `UIEventBus` (`broadcast`)
   - Contains prompt builders (`fast_prompt.py`, `eval_prompt.py`) and use-case orchestration (`TurnOrchestrator`, `BargeInHandler`, `AuctionTimer`, `IdleSilenceWatcher`, `FinOpsGuard`, `VerifyArtifactService`).
3. **`infrastructure/` (`backend/src/app/infrastructure/`):**
   - Concrete vendor and I/O adapters implementing the `application/ports/` protocols:
     - `JsonChapterCatalog` (`chapters/*.json` loader & Pydantic validator)
     - `LiteLLMGateway` (Fast streaming + Slow JSON classifier with safe neutral fallback)
     - `SQLiteFinOpsRepo`, `SQLiteMemoryRepo`, `SQLiteSessionRepo`, `SQLiteFlagRepo` (`aiosqlite` WAL)
     - Twilio adapters (`security.py`, `twiml_builder.py`, `token_issuer.py`, `relay_schemas.py` + `WebSocketRelaySink`)
     - Telemetry (`LatencyTelemetry`, `SlidingWindowRateLimiter`)
4. **`interfaces/` (`backend/src/app/interfaces/`):**
   - Thin delivery controllers with **zero business logic**:
     - `http/`: FastAPI routers pulling wired dependencies from `app.state.container` via `Depends()`.
     - `ws/`: `relay_ws.py` (`/ws/relay`), `ui_ws.py` (`/ws/ui/{caller_id}`), and `UIHub` (`ui_bus.py`).
     - `cli/`: `$0.00` interactive & adversarial simulator (`harness.py`, `adversarial.py`) reusing the exact same `TurnOrchestrator` with `TerminalRelaySink`.
5. **`bootstrap/` (`backend/src/app/bootstrap/`):**
   - `config.py`: Typed `Settings` (`pydantic-settings`) reading `.env` / environment variables.
   - `container.py`: `AppContainer.create(settings)` is the **single Composition Root** that opens SQLite, loads chapters, instantiates adapters, and wires services once per runtime lifespan.

---

## 2. Dual-Path Voice & State Architecture

```text
Caller Audio ──▶ Twilio ConversationRelay (Deepgram nova-3-general + ElevenLabs v4)
                       │
                       ▼  WS /ws/relay (Setup / Prompt / Interrupt / DTMF)
                 TurnOrchestrator
                   ├── Fast Path (blocking): build_fast_messages() ──▶ LLMGateway.stream_reply()
                   │                         ──▶ StreamingSanitizer ──▶ WebSocketRelaySink.send_text()
                   └── Slow Path (async task): build_slow_messages() ──▶ LLMGateway.evaluate_turn()
                                               ──▶ async with session.state_lock:
                                                   psych_engine.apply_turn(state, eval, chapter)
                                               ──▶ UIHub.broadcast() ──▶ WS /ws/ui/{caller_id}
```

- **State Isolation:** The Fast LLM never mutates `StateVector`. It only receives the active tactic and constraints in its `<600`-token system prompt so it can stream tokens immediately without waiting for JSON classification.
- **Concurrency & Race Safety:** `TurnOrchestrator.apply_evaluation()` acquires `session.state_lock` and applies a stale-turn guard (`eval_turn < state.turn_count - 1` merges only `new_memory_flags` and discards stale numeric deltas).
- **Zero-Trust Prompting:** The Slow evaluator marks caller transcripts as untrusted data and validates responses against `EvaluatorOutput`; provider/JSON failures degrade safely to neutral classification (`VAGUE_OR_STALL` / `CALM`).

---

## 3. Chapter-Driven Engine Design

All NPC identity, difficulty balancing, tactic instructions/fallbacks, DTMF reactions, returning-caller hooks, terminal lines, and verification artifacts live declaratively in `chapters/*.json` (`ChapterProfile`).

- **Cross-Chapter FinOps:** `caller_finops` tracks `daily_seconds_used` per `caller_id` across **all** chapters (UTC daily reset), enforcing `MAX_DAILY_SECONDS_PER_CALLER` (default `600s`).
- **Chapter-Isolated Memory:** `caller_chapter_memory` keys returning-caller history by `(caller_id, chapter_id)` so lies/outcomes in Chapter 1 do not bleed into Chapter 2+.

---

## 4. Companion SPA Architecture (`frontend/`)

A lightweight React 18 + Vite + TypeScript + Tailwind CSS SPA compiled into static assets and served directly by FastAPI (single-origin, zero CORS):

- **`useChapters`:** Hydrates chapter metadata, difficulties, briefing steps, and tactic descriptions from `GET /api/chapters`.
- **`useTwilioVoice`:** Manages `@twilio/voice-sdk` `Device` / `Call` lifecycle, forwarding `chapter_id`, `difficulty`, `caller_id`, and `client_type="browser_sdk"` into `POST /twiml`, plus mute and DTMF (`sendDigits`).
- **`useBrokerSocket`:** Maintains a reconnecting WebSocket to `/ws/ui/{caller_id}` receiving `STATE_UPDATE` and `SESSION_ENDED` frames.
- **Split-Screen HUD:** Dialer + difficulty cards + DTMF probes (`dialer/`), live `AuctionTimer` + `PsychMeters` + `TacticBadge` + `MemoryFlagsList` (`telemetry/`), and `DecryptTerminal` + `DossierModal` (`payoff/`).
