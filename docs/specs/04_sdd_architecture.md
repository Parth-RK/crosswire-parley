# `docs/04_sdd_architecture.md` — Spec-Driven Architecture Blueprint ("The Broker")

## 1. Locked Stack & Architectural Invariants

This blueprint inherits all hard constraints from Phases 1–3 (`$25.00` zero-recharge cap, inbound-only US PSTN + Browser Voice JS SDK, `$10`/`$18` Usage Triggers, 4-tier Broker psychological state machine, `<800ms` TTFB over ConversationRelay) and locks the Phase 4 implementation stack:

* **Backend Runtime:** Python 3.11+ / FastAPI / Uvicorn (single-instance async server, zero-Redis topology).
* **LLM Abstraction:** **LiteLLM (`litellm.acompletion`)** enabling zero-code hot-swapping across Gemini, OpenAI, Anthropic, DeepSeek, or local Ollama via `FAST_MODEL` and `EVAL_MODEL`.
* **Persistence:** **SQLite (`aiosqlite`)** in `WAL` mode mounted on a persistent volume (`$0` state infrastructure).
* **Tool-Calling Scope:** **`send_sms` is dropped** (eliminates US A2P 10DLC fees and approval delays). **`hangup`** (uninterruptible closing `text` + `end` frame) and **`mutate_ui`** (WebSocket state-diff broadcast) execute deterministically from the Python state engine rather than LLM function calling.
* **Companion Web UI:** **React + Vite + TypeScript + Tailwind CSS** with `@twilio/voice-sdk`, compiled in a multi-stage **`Dockerfile`** and served as static assets by FastAPI (single container, zero CORS overhead).

---

## 2. System Architecture Diagram

```mermaid
flowchart LR
    subgraph Client["Caller / Judge Edge"]
        PSTN["US PSTN Phone<br/>($0.0785/min)"]
        UI["React + Vite SPA<br/>(Twilio Voice JS SDK<br/>$0.0740/min)"]
    end

    subgraph Twilio["Twilio Cloud Edge"]
        CR["ConversationRelay<br/>Deepgram nova-3-general<br/>ElevenLabs v4 (multi)"]
        UT["Usage Triggers<br/>($10 Alert / $18 Kill)"]
    end

    subgraph Container["Single Docker Container (FastAPI + Static SPA)"]
        HTTP["HTTP Router<br/>/twiml, /token, /api/verify-intel<br/>/twilio/usage-trigger, /twilio/call-status"]
        WSR["WS /ws/relay<br/>(X-Twilio-Signature)"]
        WSU["WS /ws/ui/{caller_id}<br/>(Live State Bus)"]
        REG["In-Memory SessionRegistry<br/>(TurnContext + Auction Timer)"]
        ENG["Deterministic Psych Engine<br/>(State Math + Tactic Tree<br/>+ TTS Sanitizer)"]
        DB[("SQLite WAL<br/>broker.db")]
    end

    subgraph LLM["LiteLLM Dual-Path Router"]
        FAST["Fast Path (Streaming)<br/>FAST_MODEL (<240ms TTFT)"]
        SLOW["Slow Path (Async Task)<br/>EVAL_MODEL (JSON Classifier)"]
    end

    PSTN --> CR
    UI -- "WebRTC Audio" --> CR
    UI -- "Live State Diffs" <--> WSU
    UI -- "GET /token & POST /api/verify-intel" --> HTTP
    CR -- "POST /twiml" --> HTTP
    CR <--> WSR
    UT -- "POST /twilio/usage-trigger" --> HTTP

    WSR <--> REG
    REG <--> ENG
    ENG -- "Blocking Token Stream" --> FAST
    ENG -- "Non-Blocking asyncio.Task" --> SLOW
    ENG -- "mutate_ui()" --> WSU
    ENG -- "hangup() -> end frame" --> WSR
    REG <--> DB
    HTTP <--> DB
```

---

## 3. Repository Directory Layout

```text
the-broker/
├── Dockerfile                      # Multi-stage: Node 20 (Vite build) -> Python 3.11-slim (FastAPI)
├── docker-compose.yml              # Local dev with persistent SQLite volume
├── .env.example                    # Complete environment contract
├── LICENSE                         # MIT License (top-level for Devpost compliance)
├── README.md                       # Setup, architecture overview, judge testing guide
├── docs/
│   ├── 01_twilio_economics.md
│   ├── 02_psych_mechanics.md
│   ├── 03_voice_and_relay_spec.md
│   └── 04_sdd_architecture.md
├── backend/
│   ├── pyproject.toml              # Dependencies (fastapi, uvicorn, litellm, aiosqlite, twilio, rapidfuzz)
│   ├── cli_harness.py              # Milestone 1: Zero-cost local CLI simulator & adversarial runner
│   └── app/
│       ├── main.py                 # FastAPI app, lifespan (SQLite init), static SPA mount
│       ├── config.py               # Pydantic Settings loaded from .env
│       ├── security.py             # X-Twilio-Signature validator (HTTP + WebSocket)
│       ├── db/
│       │   ├── database.py         # aiosqlite connection pool + WAL bootstrap
│       │   ├── schema.sql          # SQLite DDL
│       │   └── repository.py       # Caller memory, session audit, FinOps daily cap & kill-switch
│       ├── engine/
│       │   ├── models.py           # Pydantic models: StateVector, EvaluatorOutput, UIEvent
│       │   ├── psych_engine.py     # Deterministic state math & active_tactic priority tree
│       │   ├── prompts.py          # Fast Path (<600 tok) & Slow Path JSON classifier prompts
│       │   ├── intel_pool.py       # 20+ noir intel sentences + fuzzy Levenshtein verifier
│       │   └── sanitizer.py        # Streaming TTS regex sanitizer + 25-word clause cap
│       ├── llm/
│       │   └── client.py           # LiteLLM async streaming (Fast) & JSON completion (Slow)
│       ├── relay/
│       │   ├── session.py          # CallSession, TurnContext, AuctionTimer, SessionRegistry
│       │   └── handler.py          # /ws/relay frame loop + 5-step barge-in recovery
│       └── routes/
│           ├── twiml.py            # POST /twiml, POST /twilio/call-status
│           ├── token.py            # GET /token (Voice JS SDK AccessToken)
│           ├── verify.py           # POST /api/verify-intel (fuzzy check + Dossier payload)
│           ├── finops.py           # POST /twilio/usage-trigger ($10 alert / $18 kill-switch)
│           └── ui_ws.py            # WS /ws/ui/{caller_id}
└── frontend/
    ├── package.json                # react, vite, tailwindcss, @twilio/voice-sdk, lucide-react
    ├── vite.config.ts              # Dev proxy to FastAPI (:8000)
    └── src/
        ├── App.tsx                 # Split-screen layout (Dialer + State Visualizer + Decrypt Terminal)
        ├── hooks/
        │   ├── useTwilioVoice.ts   # Twilio Device lifecycle, mute, hangup, difficulty param
        │   └── useBrokerSocket.ts  # /ws/ui/{caller_id} reconnectable state stream
        └── components/
            ├── DifficultySelector.tsx  # EASY / MEDIUM / HARD / HELL + accent badges
            ├── PsychMeters.tsx         # Live Compliance, Suspicion, Patience, Leverage bars + Active Tactic
            ├── AuctionTimer.tsx        # Synced countdown clock + red-alert <60s pulse
            ├── DecryptTerminal.tsx     # CRT input for session_intel_sentence verification
            └── DossierModal.tsx        # High-dopamine "INTEL VERIFIED // DEAL CLOSED" report card
```

---

## 4. SQLite Persistence & DDL (`backend/app/db/schema.sql`)

SQLite executes `PRAGMA journal_mode=WAL;`, `PRAGMA synchronous=NORMAL;`, and `PRAGMA busy_timeout=5000;` on startup so concurrent WebSocket sessions never block reads or writes.

```sql
-- 1. Returning-caller memory & FinOps per-caller daily cap
CREATE TABLE IF NOT EXISTS callers (
    caller_id           TEXT PRIMARY KEY,              -- E.164 phone or browser UUID
    last_outcome        TEXT DEFAULT 'NONE',           -- NONE | WON | LOST_SUSPICION | LOST_PATIENCE | LOST_SOLD_TO_RIVAL
    last_difficulty     TEXT DEFAULT 'MEDIUM',         -- EASY | MEDIUM | HARD | HELL
    claimed_aliases     TEXT NOT NULL DEFAULT '[]',    -- JSON array of strings
    exposed_weaknesses  TEXT NOT NULL DEFAULT '[]',    -- JSON array of memory_flags / lies
    total_attempts      INTEGER NOT NULL DEFAULT 0,
    daily_seconds_used  INTEGER NOT NULL DEFAULT 0,    -- Resets when last_call_date != UTC today
    last_call_date      TEXT NOT NULL DEFAULT '',      -- YYYY-MM-DD (UTC)
    updated_at          TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 2. Per-call audit log, win-intel verification, and Dossier Card source
CREATE TABLE IF NOT EXISTS call_sessions (
    call_sid                TEXT PRIMARY KEY,
    caller_id               TEXT NOT NULL,
    client_type             TEXT NOT NULL,             -- browser_sdk | us_pstn
    difficulty              TEXT NOT NULL,
    session_intel_sentence  TEXT NOT NULL,
    intel_released          INTEGER NOT NULL DEFAULT 0,
    intel_verified          INTEGER NOT NULL DEFAULT 0,
    call_status             TEXT NOT NULL DEFAULT 'ACTIVE',
    final_state_json        TEXT NOT NULL DEFAULT '{}',
    duration_sec            INTEGER NOT NULL DEFAULT 0,
    created_at              TEXT NOT NULL DEFAULT (datetime('now')),
    ended_at                TEXT,
    FOREIGN KEY (caller_id) REFERENCES callers(caller_id)
);

-- 3. Global FinOps kill-switch state (persists across container restarts)
CREATE TABLE IF NOT EXISTS system_flags (
    flag_key    TEXT PRIMARY KEY,
    flag_value  TEXT NOT NULL,
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

INSERT OR IGNORE INTO system_flags (flag_key, flag_value)
VALUES ('kill_switch_active', 'false');

CREATE INDEX IF NOT EXISTS idx_sessions_caller ON call_sessions(caller_id, created_at DESC);
```

---

## 5. FastAPI HTTP & WebSocket Contracts

### 5.1 HTTP Endpoints

| Method & Path | Auth / Validation | Request Payload | Response & Behavior |
| :--- | :--- | :--- | :--- |
| `GET /health` | Public | None | `200 OK`: `{"status": "ok", "kill_switch": false, "active_calls": 1}` |
| `GET /token` | Public (IP rate-limited) | Query: `caller_id` (UUID) | `200 OK`: `{"token": "<JWT>", "identity": "<caller_id>"}` (Twilio Voice JS SDK `AccessToken` with `VoiceGrant` pointing to `TWILIO_TWIML_APP_SID`, TTL `1800s`). |
| `POST /twiml` | `X-Twilio-Signature` | Twilio form body (`CallSid`, `From`, `difficulty`, `caller_id`, `client_type`) | Checks `kill_switch_active` and `daily_seconds_used < 600` (10 min/day cap). If blocked, returns `<Response><Say>Line burned. Try again tomorrow.</Say><Hangup/></Response>`. Otherwise returns exact `<ConversationRelay>` TwiML XML from `docs/03_voice_and_relay_spec.md` with difficulty-mapped ElevenLabs voice ID and opening line. |
| `POST /api/verify-intel` | Public | `{"caller_id": "uuid", "submitted_text": "..."}` | Fetches latest `call_sessions` row where `intel_released = 1`. Normalizes both strings (lowercase, strip punctuation, digits-to-words) and computes `rapidfuzz.fuzz.ratio >= 85.0`. Returns `{"verified": true, "similarity": 94.2, "dossier": {...}}` containing `difficulty`, `duration_sec`, `tactics_survived`, `top_vulnerability`, and `next_tier`. |
| `POST /twilio/usage-trigger` | `X-Twilio-Signature` | Twilio UsageTrigger form (`TriggerValue`, `CurrentValue`) | If `TriggerValue >= 18.0`, sets `system_flags.kill_switch_active = 'true'` in SQLite and logs `CRITICAL`. If `>= 10.0`, logs `WARNING` alert. Returns `204 No Content`. |
| `POST /twilio/call-status` | `X-Twilio-Signature` | Twilio `<Connect action>` form (`CallSid`, `CallDuration`) | Updates `call_sessions.duration_sec`, increments `callers.daily_seconds_used`, and ensures `SessionRegistry` cleanup. Returns `204 No Content`. |

### 5.2 WebSocket `/ws/relay` (Twilio ConversationRelay State Machine)

Validates `X-Twilio-Signature` on handshake. Maintains a per-call `CallSession` in `SessionRegistry`:

1. **`setup`:**
   * Extracts `callSid`, `difficulty`, `caller_id`, `client_type`.
   * Loads `callers` row from SQLite; initializes `StateVector` with difficulty defaults + returning-caller suspicion modifier (`+0.10` if `last_outcome == "LOST_SUSPICION"`).
   * Picks random `session_intel_sentence` from `intel_pool.py` and inserts `call_sessions` row.
   * Starts `asyncio.Task` for the server-side `AuctionTimer` (`180s` / `240s` / `300s` / `420s`).
   * Broadcasts initial state to `/ws/ui/{caller_id}` via `mutate_ui()`.
2. **`prompt`:**
   * If `last == False` (`turnState != "end"`): ignore generation (keeps connection warm).
   * If `last == True`:
     * Increments `turn_count` and appends user utterance to `conversation_history`.
     * **Fast Path:** Immediately launches `active_llm_task` streaming sanitized tokens (`lang: "multi"` on first chunk, `interruptible: true`).
     * **Slow Path:** Concurrently spawns `asyncio.create_task(run_psych_evaluator(session, turn_count, voice_prompt))`.
3. **`interrupt`:**
   * Executes the deterministic 5-step barge-in recovery from `docs/03_voice_and_relay_spec.md`: cancels `active_llm_task`, sets `abort_stream`, truncates `conversation_history` to `utteranceUntilInterrupt + " [INTERRUPTED BY CALLER]"`, increments `interrupt_count`, and waits for the next `prompt`.
4. **`dtmf`:**
   * Emits the non-blocking in-character easter egg (`0-9`, `*`, `#`) without mutating compliance.
5. **Terminal Transitions (`hangup()`):**
   * Triggered deterministically when `call_status != "ACTIVE"` (from `AuctionTimer <= 0` or `psych_engine` threshold).
   * Cancels any active stream, emits a single uninterruptible `text` frame (`"interruptible": false, "preemptible": false, "last": true`)—including verbatim English `session_intel_sentence` on `WON`—followed immediately by `{"type": "end", "handoffData": "..."}`.
6. **Disconnect Cleanup:**
   * `finally:` block cancels `active_llm_task` and `auction_timer_task`, flushes final `StateVector` + `memory_flags` to SQLite, pushes final `SESSION_ENDED` event to `/ws/ui/{caller_id}`, and removes session from `SessionRegistry`.

### 5.3 WebSocket `/ws/ui/{caller_id}` (Companion UI Bus)

Read-only server-push channel for the React SPA. Broadcasts compact JSON frames on every state mutation, timer tick (every `5s` or every `1s` when `<= 60s`), or terminal event:

```json
{
  "event": "STATE_UPDATE",
  "call_sid": "CAxxxxxxxxxxxxxxxx",
  "turn_count": 3,
  "time_remaining_sec": 185,
  "compliance": 0.45,
  "suspicion": 0.30,
  "patience": 0.72,
  "leverage_exposed": 0.15,
  "active_tactic": "CALIBRATED_QUESTION",
  "caller_lies_detected": 0,
  "memory_flags": ["claimed_cash_buyer"],
  "intel_released": false,
  "call_status": "ACTIVE"
}
```

---

## 6. Dual-LLM Pipeline & Concurrency Contract (LiteLLM)

### 6.1 Fast Path (Blocking Voice Stream)
* **Call:** `litellm.acompletion(model=settings.FAST_MODEL, messages=messages, stream=True, max_tokens=60, temperature=0.7)`
* **Prompt Budget:** `<600` tokens total system prompt hydrated with: difficulty persona/accent, current `state_vector` summary, `active_tactic` verbal pattern, returning-caller hook (Turn 0 only), and strict spoken-English rules (`<25` words, no markdown, match caller language except verbatim English on `RELEASE_INTEL`).
* **Latency Guard:** Tokens flow directly through `sanitize_tts_text()` and flush immediately to `/ws/relay`.

### 6.2 Slow Path (Async Background Evaluator)
* **Call:** `litellm.acompletion(model=settings.EVAL_MODEL, messages=eval_messages, response_format={"type": "json_object"}, temperature=0.0, max_tokens=150)`
* **Output Schema:** Validated via Pydantic (`EvaluatorOutput`): `caller_intent`, `caller_tone`, `contradiction_detected`, `contradiction_detail`, `new_memory_flags`.
* **Concurrency & Stale-Turn Guard:**
  * Protected by `session.state_lock = asyncio.Lock()`.
  * Captures `eval_turn = session.state.turn_count` at launch.
  * When LiteLLM returns: acquires `state_lock`. If `eval_turn < session.state.turn_count - 1` (stale by >1 turn), merges only `new_memory_flags` and discards numeric deltas. Otherwise runs `psych_engine.apply_turn()` (deterministic math + tactic selection) and calls `mutate_ui()`.
  * **Immediate Terminal Check:** If the evaluator pushes `compliance >= win_threshold`, `suspicion >= 1.0`, or `patience <= 0.0`, the engine queues the terminal `active_tactic` (`RELEASE_INTEL` / `TERMINATE_HANGUP`) so the very next response—or immediate preemption if idle—executes `hangup()`.

---

## 7. Multi-Stage `Dockerfile` & React/Vite Serving

The container builds the React/Vite SPA in Stage 1 and copies `frontend/dist` into FastAPI's static directory in Stage 2. FastAPI serves API/WebSocket routes first and mounts `StaticFiles(directory="static", html=True)` at `/` for SPA routing.

```dockerfile
# Stage 1: Build React + Vite Companion UI
FROM node:20-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Python FastAPI Runtime
FROM python:3.11-slim AS runtime
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SQLITE_PATH=/data/broker.db

RUN mkdir -p /data
COPY backend/pyproject.toml ./
RUN pip install --no-cache-dir .

COPY backend/ ./
COPY --from=frontend-builder /app/frontend/dist ./static

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--ws-ping-interval", "20", "--ws-ping-timeout", "20"]
```

---

## 8. Environment Contract (`.env.example`)

```ini
# --- Server ---
PUBLIC_HOST=your-app.example.com          # Hostname without https:// (used for wss:// and TwiML action)
SQLITE_PATH=/data/broker.db
ENVIRONMENT=production                    # development | production (disables sig check only if development)

# --- LiteLLM Dual-Path Models ---
FAST_MODEL=gemini/gemini-2.5-flash        # Swap freely: openai/gpt-4.1-mini, anthropic/claude-3-5-haiku, ollama/...
EVAL_MODEL=gemini/gemini-2.5-flash
GEMINI_API_KEY=
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# --- Twilio Core & Voice JS SDK ---
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_API_KEY_SID=SKxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_API_KEY_SECRET=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_TWIML_APP_SID=APxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_PHONE_NUMBER=+1xxxxxxxxxx

# --- ElevenLabs v4 Voice IDs (VOICE_ID-v4-SPEED_STABILITY_SIMILARITY) ---
VOICE_ID_EASY=xxxxxxxx-v4-1.02_0.55_0.75
VOICE_ID_MEDIUM=xxxxxxxx-v4-1.08_0.45_0.80
VOICE_ID_HARD=xxxxxxxx-v4-0.95_0.75_0.85
VOICE_ID_HELL=xxxxxxxx-v4-1.12_0.35_0.80

# --- FinOps Guardrails ---
MAX_DAILY_SECONDS_PER_CALLER=600          # 10 min/day cap per caller_id
USAGE_ALERT_USD=10.00
USAGE_KILL_SWITCH_USD=18.00
```

---

## Handoff: Implementation Checklist

Strict atomic build order. Do not advance to the next milestone until every verification gate passes.

### Milestone 1: Zero-Cost Core Engine & CLI Harness (`$0.00` Twilio Spend)
* [ ] **M1.1:** Initialize `backend/` with `pyproject.toml`, `config.py`, and `db/schema.sql` (`aiosqlite` WAL bootstrap + repository CRUD).
* [ ] **M1.2:** Implement `engine/models.py`, `engine/psych_engine.py` (exact Phase 2 math + tactic priority tree), `engine/intel_pool.py` (20+ sentences + `rapidfuzz` `>= 85%`), and `engine/sanitizer.py` (exact Phase 3 regex pipeline + 25-word cap).
* [ ] **M1.3:** Implement `llm/client.py` (LiteLLM Fast streaming + Slow JSON evaluator) and `engine/prompts.py`.
* [ ] **M1.4:** Build `cli_harness.py` to play all 4 difficulty tiers in terminal, printing live `state_vector` diffs after every turn.
* [ ] **Gate M1:** Verify `WON`, `LOST_SUSPICION`, `LOST_PATIENCE`, `COMMITMENT_TRAP`, and returning-caller memory persistence locally via CLI + `pytest`.

### Milestone 2: FastAPI Server, ConversationRelay & FinOps Guardrails
* [ ] **M2.1:** Implement `security.py` (`X-Twilio-Signature` for HTTP + WebSocket) and `routes/finops.py` (`POST /twilio/usage-trigger` `$10`/`$18` kill-switch).
* [ ] **M2.2:** Implement `routes/twiml.py` (`POST /twiml` with 4-voice selection + daily cap check, `POST /twilio/call-status`) and `routes/token.py` (`GET /token`).
* [ ] **M2.3:** Implement `relay/session.py` (`SessionRegistry`, `TurnContext`, `AuctionTimer`) and `relay/handler.py` (`/ws/relay` event loop, 5-step barge-in history truncation, non-interruptible terminal `hangup()`).
* [ ] **M2.4:** Implement `routes/ui_ws.py` (`/ws/ui/{caller_id}`) and `routes/verify.py` (`POST /api/verify-intel`).
* [ ] **Gate M2:** Expose locally via `ngrok`, run 1 short Browser SDK or US PSTN test call verifying `<800ms` TTFB, barge-in truncation, `language="multi"`, and clean `end` frame hangup.

### Milestone 3: React/Vite Companion UI & Docker Deployment
* [ ] **M3.1:** Scaffold `frontend/` (React + Vite + TypeScript + Tailwind) with `useTwilioVoice.ts` (`@twilio/voice-sdk`) and `useBrokerSocket.ts`.
* [ ] **M3.2:** Build `DifficultySelector`, `PsychMeters`, `AuctionTimer`, `DecryptTerminal`, and `DossierModal` (CRT green-flash takeover + vulnerability report).
* [ ] **M3.3:** Build and run the multi-stage `Dockerfile` locally (`docker compose up --build`); verify FastAPI serves the compiled React SPA at `/` with zero CORS errors and persistent `/data/broker.db`.
* [ ] **M3.4:** Deploy container to a US-East host (`us-east-1` / Virginia region for `~35ms` Twilio POP hop), configure Twilio Webhook URLs + `$10`/`$18` Usage Triggers, and proceed to Phase 5 (`docs/05_test_and_hardening.md`).