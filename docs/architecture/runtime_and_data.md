# Runtime Flows & Data Model

## 1. HTTP & WebSocket Surface

| Endpoint | Method / Proto | Auth / Guard | Handler | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `/health` | `GET` | Public | `interfaces/http/health.py` | Reports `status`, `kill_switch`, `active_calls`, and loaded `chapters`. |
| `/api/chapters` | `GET` | Public | `interfaces/http/chapters.py` | Returns `default_chapter_id` and sanitized `ChapterSummary` metadata (artifacts excluded). |
| `/token` | `GET` | IP Sliding Window (`TOKEN_RATE_LIMIT_PER_HOUR`) | `interfaces/http/token.py` | Mints short-lived (`1800s`) Twilio `AccessToken` + `VoiceGrant`. |
| `/twiml`, `/voice` | `POST` | `X-Twilio-Signature` (prod) + `FinOpsGuard` | `interfaces/http/twiml.py` | Renders chapter-driven `<ConversationRelay>` TwiML or blocked `<Say><Hangup/></Response>`. |
| `/twilio/call-status` | `POST` | `X-Twilio-Signature` (prod) | `interfaces/http/twiml.py` | Records uncounted call duration delta and removes session from `SessionRegistry`. |
| `/twilio/usage-trigger` | `POST` | `X-Twilio-Signature` (prod) | `interfaces/http/finops.py` | Logs soft alert above `USAGE_ALERT_USD` and flips persistent SQLite kill switch above `USAGE_KILL_SWITCH_USD`. |
| `/api/verify-intel` | `POST` | Public | `interfaces/http/verify.py` | Verifies heard artifact via `rapidfuzz` (`>= 85%`) and returns `PsychologicalDossier`. |
| `/ws/relay` | `WS` | `X-Twilio-Signature` (prod) | `interfaces/ws/relay_ws.py` | Twilio ConversationRelay frame loop (`setup`, `prompt`, `interrupt`, `dtmf`, `error`). |
| `/ws/ui/{caller_id}` | `WS` | Read-only push | `interfaces/ws/ui_ws.py` | Streams `STATE_UPDATE` and `SESSION_ENDED` JSON events to the React UI. |

---

## 2. ConversationRelay Turn & Barge-In Lifecycle

1. **Setup (`type: "setup"`):**
   - `TurnOrchestrator.bootstrap_session()` resolves `ChapterProfile`, hydrates `ReturningCallerContext` from `caller_chapter_memory`, picks a session-bound artifact sentence, inserts `call_sessions`, enforces `PSTN_MAX_DURATION_SEC` on `us_pstn`, and registers the `CallSession` in `SessionRegistry`.
   - `AuctionTimer` (1s tick) and `IdleSilenceWatcher` (15s warn / 30s hangup) start concurrently.
2. **Caller Utterance (`type: "prompt"` with `last: true`):**
   - Previous in-flight turn tasks are cancelled.
   - `session.touch()` resets idle silence tracking.
   - **Fast Path** builds a `<600`-token system prompt from `ChapterProfile` + active tactic and streams tokens through `StreamingSanitizer` (stripping `*stage*`, `[brackets]`, markdown, emojis, URLs; normalizing `$50k` -> `50 grand`, `%` -> `percent`, `&` -> `and`; hard-capping non-terminal replies at 28 words on clause boundaries).
   - **Slow Path** runs concurrently as an `asyncio.Task` calling `LLMGateway.evaluate_turn()` and passes `EvaluatorOutput` to `apply_evaluation()`.
3. **Barge-In (`type: "interrupt"`):**
   - `BargeInHandler.handle_interrupt()` executes the 5-step recovery:
     1. Sets `ctx.abort_stream` and cancels `ctx.active_llm_task`.
     2. Reads `utteranceUntilInterrupt`. If non-empty, rewrites `conversation_history[assistant_msg_index]` to `"{spoken} [INTERRUPTED BY CALLER]"`. If empty, pops the unplayed assistant turn.
     3. Clears `ctx.assistant_msg_index`.
     4. Calls `session.record_interrupt()` (more than 2 interrupts in 30s sets `interrupted_broker=True` for the Slow evaluator).
     5. Waits for the next `prompt` (`last: true`) frame containing what the caller interrupted with.
4. **Terminal Transitions (`WON`, `LOST_SUSPICION`, `LOST_PATIENCE`, `LOST_SOLD_TO_RIVAL`):**
   - `TurnOrchestrator.hangup()` sends a single uninterruptible (`interruptible: false`, `preemptible: false`) `TextFrame` (`last: true`), followed immediately by `EndFrame` (`{"type": "end", "handoffData": ...}`), persists `call_sessions` and `caller_chapter_memory`, broadcasts `SESSION_ENDED`, and removes the session.

---

## 3. SQLite WAL Persistence Model

Defined in `backend/src/app/infrastructure/persistence/sqlite/schema.sql` with `PRAGMA journal_mode=WAL`, `PRAGMA synchronous=NORMAL`, `PRAGMA busy_timeout=5000`, and `PRAGMA foreign_keys=ON`:

1. **`caller_finops` (`caller_id` PK):**
   - Tracks `daily_seconds_used` and `last_call_date` (`YYYY-MM-DD` UTC).
   - Shared across all chapters so switching chapters never bypasses `MAX_DAILY_SECONDS_PER_CALLER` (`600s`).
   - Resets automatically when `last_call_date != utc_today()`.
2. **`caller_chapter_memory` (`(caller_id, chapter_id)` PK):**
   - Tracks `last_outcome`, `last_difficulty`, `claimed_aliases` (JSON array), `exposed_weaknesses` (JSON array), and `total_attempts`.
   - Isolated per chapter so Chapter 1 reputation does not leak into Chapter 2+.
3. **`call_sessions` (`call_sid` PK):**
   - Stores `caller_id`, `chapter_id`, `client_type`, `difficulty`, `session_intel_sentence`, `intel_released`, `intel_verified`, `call_status`, `final_state_json`, `duration_sec`, `created_at`, `ended_at`.
   - `record_call_duration()` adds only `max(session.duration_sec, reported) - session.duration_sec` to `caller_finops`, making duplicate Twilio status callbacks idempotent.
4. **`system_flags` (`flag_key` PK):**
   - Stores `kill_switch_active` (`"false"` / `"true"`), surviving container restarts via the mounted `/data` volume.
