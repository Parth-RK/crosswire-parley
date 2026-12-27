# Architecture Overview

Crosswire Parley uses **Clean Architecture (Hexagonal / Ports & Adapters)** so deterministic state math, VOI pricing, TTS sanitization, artifact verification, and turn orchestration run in tests with zero Twilio, LLM, FastAPI, or SQLite imports.

## 1. Dependency Rule (Inward-Only)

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

### Layer boundaries

1. **`domain/` (`backend/src/app/domain/`):**
   Pure Python, Pydantic v2 models, and `rapidfuzz` (used in `verifier.py` and `identity.py`). It has zero imports from `fastapi`, `starlette`, `twilio`, `litellm`, or `aiosqlite`. `psych_engine.apply_turn()`, `psych_engine.tick()`, `economics.py`, and `identity.py` return new models without mutating inputs. An AST scan in `tests/unit/domain/test_psych_engine.py` enforces this boundary.
2. **`application/` (`backend/src/app/application/`):**
   Depends only on `domain/` and `typing.Protocol` ports in `application/ports/`:
   - `LLMGateway` (`stream_reply`, `evaluate_turn`) and `StoryGenerator`
   - `FinOpsRepo`, `MemoryRepo`, `RelationshipRepo`, `SessionRepo`, `FlagRepo`, `CustomStoryRepo`, `DealSettlementRepo`
   - `ChapterCatalog` (`get`, `list_all`, `default_chapter`)
   - `RelaySink` (`send_text`, `end_call`, `close`) and `UIEventBus` (`broadcast`)
   Holds the prompt builders (`fast_prompt.py`, `eval_prompt.py`, `story_gen_prompt.py`) and services (`TurnOrchestrator`, `StoryResolver`, `GenerateStoryService`, `BargeInHandler`, `AuctionTimer`, `IdleSilenceWatcher`, `FinOpsGuard`, `VerifyArtifactService`).
3. **`infrastructure/` (`backend/src/app/infrastructure/`):**
   Implements those ports with concrete adapters: `JsonChapterCatalog`, `LiteLLMGateway` (streaming replies, JSON evaluation, custom story generation), SQLite WAL repositories, Twilio helpers (`security.py`, `twiml_builder.py`, `token_issuer.py`, `relay_schemas.py`), and telemetry (`LatencyTelemetry`, `SlidingWindowRateLimiter`, `UITokenSigner`).
4. **`interfaces/` (`backend/src/app/interfaces/`):**
   Thin FastAPI HTTP routers, WebSocket endpoints (`/ws/relay`, `/ws/ui/{caller_id}`), and the local CLI simulator (`harness.py`, `adversarial.py`) that reuses the same `TurnOrchestrator`.
5. **`bootstrap/` (`backend/src/app/bootstrap/`):**
   `config.py` loads typed settings from `.env`. `container.py` (`AppContainer.create`) opens SQLite, loads chapters, and wires every adapter once on startup.

## 2. Bounded Perceive-then-Speak Turn Pipeline

```text
Caller Audio ──▶ Twilio ConversationRelay (Deepgram nova-3-general + ElevenLabs v4 / Twilio default)
                       │
                       ▼  WS /ws/relay (setup / prompt / interrupt / dtmf / error)
                 TurnOrchestrator
                   ├── 1. Launch Slow Path: build_slow_messages() ──▶ LLMGateway.evaluate_turn()
                   │      Wait up to EVAL_WAIT_MS (550ms default; 1200ms near terminal)
                   ├── 2. Python validates under state_lock:
                   │      sanitize_evaluation() -> calculate_deltas() -> typed MemoryEntry merge
                   │      -> identity/name rules -> VOI offer & cheap-talk escrow guard -> utility tactic
                   └── 3. Fast Path: build_fast_messages() (DEAL + RELATIONSHIP + private read, <450 words)
                          ──▶ LLMGateway.stream_reply() ──▶ StreamingSanitizer ──▶ WebSocketRelaySink
                          (If eval missed the 550ms deadline, stream with prior state and apply eval async.)
```

- **State isolation:** The Fast LLM never mutates `StateVector`. It reads qualitative trust/patience labels, the active tactic, the authoritative `DEAL:` block (never budget cap, walkaway floor, rival ceiling, or release PIN), and the evaluator's private read.
- **Race safety:** `apply_evaluation()` acquires `session.state_lock`. If `eval_turn < state.turn_count - 1`, it merges `memory_entries` only and discards stale numeric deltas.
- **Zero-trust evaluation:** Caller utterances are passed as untrusted data and validated against `EvaluatorOutput`. Failed evaluations fall back to zero deltas, drop stale private reads, and emit a degraded-analyst notice after three consecutive failures.
- **Two-pillar win gate:** For stories with VOI `economics`, reaching `compliance >= win_threshold` holds at `FINAL_TEST` until payment is verified via `POST /api/deal/stage-escrow` plus the 4-digit PIN (spoken or DTMF `#PIN#`).

## 3. Chapter (*WHO*) vs. Story (*WHAT*)

- **`ChapterProfile`** owns the NPC identity, voice traits, banned phrases, social rules, language rule, DTMF reactions, 4 difficulty curves, and 15 tactics.
- **`StoryPack`** owns the plot: public brief, server-only `npc_context` and `domain_scope`, VOI `economics`, per-tier `tier_overlays`, `loss_fallout`, `returning_hooks`, `callback_hooks`, and secret `leads`.
- **Memory boundaries:**
  - `caller_finops` tracks `daily_seconds_used` per `caller_id` across all chapters (UTC reset, `600s` default cap; preserved across identity rotation).
  - `caller_relationships` tracks NPC-wide trust score, stage (`BURNED` through `INNER_CIRCLE`), and earned `known_name` per `(caller_id, chapter_id)`. Custom stories read it but never write to it.
  - `caller_chapter_memory` scopes case history per preset story (`chapter_id` for the default story, `chapter_id:story_id` for alternate presets). Custom stories never overwrite it.

## 4. Companion SPA (`frontend/`)

React 18, Vite 5, TypeScript, and Tailwind CSS 3 compiled into static assets served from FastAPI on a single origin:

- `useChapters` fetches chapter metadata, difficulty starting stats, preset stories, and public briefs from `GET /api/chapters`.
- `useHealth` polls `GET /health` to drive security, Twilio configuration, and FinOps badges from server state.
- `useCallerId` manages the persistent browser `caller_id` and supports burner rotation via `POST /api/caller-identity/rotate`.
- `useTwilioVoice` manages `@twilio/voice-sdk` `Device` / `Call` lifecycle and passes `chapter_id`, `story_id`, `difficulty`, `caller_id`, and `client_type="browser_sdk"` to `POST /twiml`.
- `useBrokerSocket` stays in standby until `ui_token` is issued, then connects to `/ws/ui/{caller_id}` for `STATE_UPDATE`, `SESSION_ENDED`, and live `TRANSCRIPT` events.
- Components split across `layout/` (`HeaderBar`), `dialer/` (`DifficultySelector`, `CallControls`, `AuctionTimer`, `IdentityMemoryPanel`), `telemetry/` (`PsychMeters`, `DealDeskStrip`, `TacticBadge`, `MemoryFlagsList`), and `payoff/` (`DecryptTerminal`, `DossierModal`, `PostLossDebrief`). An `ErrorBoundary` wraps the root app.
