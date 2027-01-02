# `docs/specs/04_sdd_architecture.md`: System Architecture & Service Contracts

This blueprint defines the runtime stack, hexagonal boundaries, database DDL contract, HTTP/WebSocket surface, dual-LLM concurrency rules, and single-container deployment layout.

## 1. Stack & Architectural Rules

- Backend: Python 3.11+, FastAPI, Uvicorn (`--workers 1` while `SessionRegistry`, `UIHub`, and rate limiters live in memory).
- LLM gateway: LiteLLM (`FAST_MODEL` for streaming speech, `EVAL_MODEL` for JSON evaluation and custom-story generation), swappable via `.env`.
- Persistence: SQLite via `aiosqlite` in `WAL` mode on a persistent volume. No Redis required.
- Voice and actions: no `send_sms` tool (avoids A2P 10DLC overhead). Terminal hangups (`text` + `end`) and UI updates run deterministically from Python state transitions, never from LLM function calls.
- Frontend: React 18, Vite 5, TypeScript, Tailwind CSS 3, and `@twilio/voice-sdk`, compiled in a multi-stage `Dockerfile` and served from FastAPI on the same origin.

## 2. System Flow

```mermaid
flowchart LR
    subgraph Edge["Caller Edge"]
        PSTN["US PSTN Phone<br/>(Inbound Voice)"]
        UI["React + Vite SPA<br/>(Twilio Voice JS SDK)"]
    end

    subgraph Twilio["Twilio Cloud"]
        CR["ConversationRelay<br/>Deepgram nova-3-general<br/>ElevenLabs v4 (multi)"]
        UT["Usage Triggers"]
    end

    subgraph App["FastAPI Container (--workers 1)"]
        HTTP["HTTP Routers<br/>/health, /token, /twiml, /voice<br/>/api/*, /twilio/*"]
        WSR["WS /ws/relay<br/>(X-Twilio-Signature)"]
        WSU["WS /ws/ui/{caller_id}<br/>(HMAC ui_token)"]
        ORCH["TurnOrchestrator<br/>(SessionRegistry, Timers, Barge-In)"]
        DOM["Pure Domain<br/>(Psych, VOI, Identity, Sanitizer, Verifier)"]
        DB[("SQLite WAL v5<br/>7 Tables")]
    end

    subgraph LLM["LiteLLM Gateway"]
        FAST["FAST_MODEL (Stream)"]
        SLOW["EVAL_MODEL (JSON + Story Gen)"]
    end

    PSTN --> CR
    UI -- "WebRTC" --> CR
    UI -- "REST + Escrow" --> HTTP
    WSU -- "State + Transcript" --> UI
    CR -- "POST /twiml" --> HTTP
    CR <--> WSR
    UT -- "POST /twilio/usage-trigger" --> HTTP
    WSR <--> ORCH
    ORCH <--> DOM
    ORCH --> FAST
    ORCH --> SLOW
    ORCH --> WSU
    ORCH <--> DB
    HTTP <--> DB
```

## 3. Canonical Package Layout

```text
crosswire-parley/
├── Dockerfile                    # Node 20 build -> Python 3.11-slim runtime
├── docker-compose.yml            # Persistent /data volume
├── .env.example                  # Environment contract (source of truth)
├── chapters/*.json               # Declarative ChapterProfile + StoryPack files
├── docs/                         # architecture/, how-to/, specs/
├── backend/
│   ├── pyproject.toml            # Package, pytest, ruff, mypy config
│   ├── src/app/
│   │   ├── main.py               # FastAPI app + lifespan + static SPA mount
│   │   ├── bootstrap/            # config.py (Settings), container.py (AppContainer)
│   │   ├── domain/               # Pure models & services (zero vendor imports)
│   │   ├── application/          # Ports (Protocols), prompts, orchestrator services
│   │   ├── infrastructure/       # Chapters, LiteLLM, SQLite WAL, Twilio, telemetry
│   │   └── interfaces/           # http/, ws/, cli/
│   └── tests/                    # unit/domain, unit/application, integration
└── frontend/                     # React + Vite + TS + Tailwind + Vitest
```

See `docs/architecture/repo_map.md` for the full file-by-file tree.

## 4. SQLite WAL Schema Contract (`SCHEMA_VERSION = 5`)

Configure on connect: `journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=5000`, `foreign_keys=ON`. Apply additive `ALTER TABLE` migrations for legacy v1–v3 databases up to v5.

Required tables (7):
1. `caller_finops` (`caller_id` PK): `daily_seconds_used`, `last_call_date` (UTC `YYYY-MM-DD`). Shared across chapters; copied on identity rotation.
2. `caller_chapter_memory` (`(caller_id, chapter_id)` PK): story-scoped case memory (`chapter_id` for default story, `chapter_id:story_id` for alternate presets). Holds outcome, difficulty, aliases, weaknesses, attempt/win counts, last call/story/lead refs, `last_verdict_code` (only when verified), release/verify flags, and timestamps.
3. `caller_relationships` (`(caller_id, chapter_id)` PK): chapter-wide trust score, stage, `known_name`, aliases, call/win counts, consecutive suspicion losses, and last outcome. Read-only for custom stories.
4. `call_sessions` (`call_sid` PK): `caller_id`, `chapter_id`, `client_type`, `difficulty`, `session_intel_sentence`, `intel_released`, `intel_verified`, `call_status`, `final_state_json`, `duration_sec`, `created_at`, `ended_at`. Add only uncounted duration deltas so duplicate status callbacks are idempotent.
5. `system_flags` (`flag_key` PK): persistent flags, seeded with `('kill_switch_active', 'false')`.
6. `custom_stories` (`story_id` PK): caller-owned generated `StoryPack` JSON with UTC `expires_at` (24h TTL; prune expired rows lazily on insert).
7. `deal_settlements` (`id` PK, `UNIQUE(call_sid, idempotency_key)`): idempotent escrow audit log (`call_sid`, `caller_id`, `idempotency_key`, `amount_usd`, `rail`, `escrow_ref`, `status`, `created_at`).

Indexes:
- `idx_sessions_caller ON call_sessions(caller_id, chapter_id, created_at DESC)`
- `idx_custom_stories_owner ON custom_stories(caller_id, chapter_id, expires_at)`

## 5. HTTP & WebSocket Contract Surface

| Endpoint | Method / Proto | Auth / Guard | Behavior |
| :--- | :--- | :--- | :--- |
| `/health` | `GET` | Public | Liveness, kill-switch, active calls, chapter count, security & Twilio flags. |
| `/api/chapters` | `GET` | Public | Public chapter/story summaries only (strip server-only context, leads, pricing floors, opening/fallback lines). |
| `/api/caller-memory` | `GET` | Public | Safe relationship & case metadata (`404` on unknown chapter; `last_verdict_code` only if verified). |
| `/api/caller-identity/rotate` | `POST` | Per-IP rate limit (`10/hr`) | Mints new `browser-{uuid4}` and copies today's `daily_seconds_used`. |
| `/api/custom-story` | `POST` | Kill-switch (`503`) + IP limit (`5/hr`) | Generates, validates (`story_validator.py`), and persists a 24h caller-scoped custom story. |
| `/api/deal/stage-escrow` | `POST` | `Idempotency-Key` (8–64 chars) + HMAC `ui_token` + session ownership | Debits budget into an idempotent escrow hold; mints `UETR-XXXX` + 4-digit PIN when earnest is met (masks PIN on `SHORTFALL`). |
| `/api/session-status` | `GET` | Public | Reload-safe flag showing whether latest session released/verified intel. |
| `/api/verify-intel` | `POST` | Public | Fuzzy match (`>= artifact_match_threshold`); marks verified, applies `+0.03` preset bonus, returns dossier + deal grade. |
| `/token` | `GET` | Per-IP rate limit (`10/hr`) | Rejects blank or `+`-prefixed `caller_id` (`400`); `503` if Twilio unconfigured. Returns VoiceGrant JWT + HMAC `ui_token` (`1800s` TTL). |
| `/twiml`, `/voice` | `POST` | `X-Twilio-Signature` (prod) + `FinOpsGuard` | Returns `<ConversationRelay>` TwiML or `<Response><Say>...</Say><Hangup/></Response>`. |
| `/twilio/call-status` | `POST` | `X-Twilio-Signature` (prod) | Persists duration delta, removes session, returns `<Hangup/>` XML. |
| `/twilio/usage-trigger` | `POST` | `X-Twilio-Signature` (prod) | Soft alert warning or persistent kill switch; returns `204`. |
| `/ws/relay` | `WS` | `X-Twilio-Signature` (prod, close `1008`) | ConversationRelay loop; enforces concurrency cap (`1008`). |
| `/ws/ui/{caller_id}` | `WS` | HMAC `ui_token` query param (close `1008`) | Pushes `STATE_UPDATE`, `SESSION_ENDED`, and `TRANSCRIPT` (masks `RELEASE_INTEL` until decrypted). |

## 6. Dual-LLM Concurrency & Container Contract

- Fast path: `stream=True`, `max_tokens=FAST_MAX_TOKENS` (`100`), compact `<650`-token prompt, streamed through `StreamingSanitizer`. Never mutates `StateVector`.
- Slow path: `response_format={"type": "json_object"}`, `max_tokens=EVAL_MAX_TOKENS` (`350`), `temperature=0.0`. Protected by `session.state_lock`.
- Bounded wait & stale-turn guard: await the evaluator up to `EVAL_WAIT_MS` (`550ms`, or `1200ms` near terminal states). When applying an evaluation captured at `eval_turn`, if `eval_turn < state.turn_count - 1`, merge `memory_entries` only and discard numeric deltas.
- Container deployment: Stage 1 builds `frontend/` with Node 20; Stage 2 installs `backend/` on Python 3.11-slim, copies `chapters/` and built static assets to `./static`, exposes `8000`, sets `FORWARDED_ALLOW_IPS` (override in production for your reverse proxy), and launches Uvicorn with `--proxy-headers --ws-ping-interval 20 --ws-ping-timeout 20` and `--workers 1`.
- Environment contract: maintain all variable definitions and defaults in `.env.example` and `backend/src/app/bootstrap/config.py`.
