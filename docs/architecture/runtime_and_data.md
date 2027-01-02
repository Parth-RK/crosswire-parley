# Runtime Flows & Data Model

## 1. HTTP & WebSocket Surface

| Endpoint | Method / Proto | Auth / Guard | Handler | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `/health` | `GET` | Public | `interfaces/http/health.py` | Reports `status`, `kill_switch`, `active_calls`, `chapters`, `enforce_signatures`, `usage_alert_usd`, `usage_kill_switch_usd`, and `twilio_configured`. |
| `/api/chapters` | `GET` | Public | `interfaces/http/chapters.py` | Returns `default_chapter_id` and public `ChapterSummary` metadata (excludes `npc_context`, `domain_scope`, `leads`, `economics`, `opening_line`, `prompt_instruction`, and `fallback_line`). |
| `/api/caller-memory` | `GET` | Public (`caller_id`, `chapter_id`, optional `story_id`) | `interfaces/http/caller_memory.py` | Returns allowlisted relationship stage, earned `known_name`, `alias_count`, attempt/win counts, and `last_verdict_code` (only when verified). Returns `404` for unknown chapters. |
| `/api/caller-identity/rotate` | `POST` | IP limit (`10/hr`, hardcoded in `container.py`) | `interfaces/http/caller_memory.py` | Mints a fresh `browser-{uuid4}` `caller_id` and copies today's `daily_seconds_used` (max of both IDs) so rotating identity never resets the FinOps quota. |
| `/api/custom-story` | `POST` | Kill-switch (`503`) + IP limit (`STORY_RATE_LIMIT_PER_HOUR`, `5/hr`) | `interfaces/http/custom_story.py` | Generates, validates, and stores a 24h caller-scoped custom `StoryPack` (`stakes_tier` mapped in Python). Returns public fields only (`400` validation, `403` disabled, `404` chapter, `429` rate limit, `502` LLM failure). |
| `/api/deal/stage-escrow` | `POST` | `Idempotency-Key` (8–64 chars) + HMAC `ui_token` + session ownership | `interfaces/http/deal.py` | Debits caller budget into an idempotent escrow hold under `state_lock`. Mints `UETR-XXXX` and 4-digit `escrow_pin` once earnest is met; masks PIN on `SHORTFALL`. |
| `/api/session-status` | `GET` | Public (`caller_id`, optional `chapter_id`) | `interfaces/http/verify.py` | Reports whether the caller's latest session released/verified intel so `DecryptTerminal` survives page reloads and PSTN wins. |
| `/api/verify-intel` | `POST` | Public | `interfaces/http/verify.py` | Fuzzy-matches submitted text via `rapidfuzz` (default `artifact_match_threshold = 85.0%`), atomically marks verified (awarding `+0.03` trust bonus on non-custom stories), and returns `PsychologicalDossier` with epilogue and Deal Grade. Returns `404` if no session released intel. |
| `/token` | `GET` | IP limit (`TOKEN_RATE_LIMIT_PER_HOUR`, `10/hr`) | `interfaces/http/token.py` | Rejects blank or `+`-prefixed PSTN `caller_id` (`400`); returns `503` if Twilio is unconfigured. Mints short-lived (`1800s`) Twilio `AccessToken` + `VoiceGrant` plus HMAC `ui_token` (`1800s`) for `/ws/ui` and `/api/deal/stage-escrow`. |
| `/twiml`, `/voice` | `POST` | `X-Twilio-Signature` (prod) + `FinOpsGuard` | `interfaces/http/twiml.py` | Renders `<ConversationRelay>` TwiML with story-aware `welcomeGreeting` (and callback hooks) or `<Response><Say>...</Say><Hangup/></Response>` when blocked. |
| `/twilio/call-status` | `POST` | `X-Twilio-Signature` (prod) | `interfaces/http/twiml.py` | Records uncounted `CallDuration` delta in `caller_finops`, removes finished session from `SessionRegistry`, and returns `<Hangup/>` XML. |
| `/twilio/usage-trigger` | `POST` | `X-Twilio-Signature` (prod) | `interfaces/http/finops.py` | Logs a warning at `USAGE_ALERT_USD`, flips persistent `kill_switch_active` at `USAGE_KILL_SWITCH_USD`, and returns `204`. |
| `/ws/relay` | `WS` | `X-Twilio-Signature` (prod, close `1008`) | `interfaces/ws/relay_ws.py` | ConversationRelay loop (`setup`, `prompt`, `interrupt`, `dtmf`, `error`). Closes `1008` on concurrency cap. |
| `/ws/ui/{caller_id}` | `WS` | HMAC `ui_token` query param (close `1008`) | `interfaces/ws/ui_ws.py` | Pushes initial active state if present, then broadcasts `STATE_UPDATE`, `SESSION_ENDED`, and `TRANSCRIPT` events. Masks `RELEASE_INTEL` text until decrypted. |

`SessionRegistry`, `SlidingWindowRateLimiter`, and `UIHub` live in process memory, so run Uvicorn with `--workers 1`.

## 2. Turn, Settlement & Barge-In Lifecycle

1. Setup (`type: "setup"`): `TurnOrchestrator.bootstrap_session()` resolves `ChapterProfile` and `StoryPack` (preset or caller-owned `dyn_*`), hydrates `caller_relationships` and story-scoped `caller_chapter_memory`, computes `recency_bucket` (`immediate`, `recent`, `same_day`, `later`), derives tier VOI economics (`market_clearing_price_usd`, ask, walkaway floor, rival start/ceiling, caller budget cap, and stage-adjusted earnest `%`), inserts `call_sessions`, caps `us_pstn` duration at `PSTN_MAX_DURATION_SEC`, and starts `AuctionTimer` (1s tick) and `IdleSilenceWatcher` (15s warn / 30s hangup).
2. Caller utterance (`type: "prompt"` with `last: true`):
   - Previous turn tasks are cancelled and `session.touch()` resets idle tracking.
   - `eval_task` launches `build_slow_messages()` -> `LLMGateway.evaluate_turn()`. `TurnOrchestrator` waits up to `EVAL_WAIT_MS` (`550ms` default, `1200ms` near terminal) before starting fast speech.
   - Under `session.state_lock`, `psych_engine.apply_turn()` runs `sanitize_evaluation()`, computes graded deltas, merges typed `MemoryEntry` slots (`fact`, `term`, `tell`, `unclear`), updates `CallerProfile` EMAs and archetype, evaluates identity/name claims and repeat-intel guards, parses offers/FX/multipliers, blocks cheap-talk `claimed_payment_sent` bluffs, applies non-cash leverage discounts (`0%–15%`), and selects the next tactic via utility scoring with cooldown and fatigue.
   - `build_fast_messages()` streams the reply through `StreamingSanitizer` (stripping stage directions, markdown, emojis, and URLs; normalizing `$50k` -> `50 grand`, `%` -> `percent`, `&` -> `and`; targeting `<25` words in the prompt with a `28`-word hard cap and `6`-word clause grace on non-terminal replies). `find_banned_phrases()` logs contraction-expanded phrase hits.
   - If the evaluator fails, `consecutive_eval_failures` increments, stale private reads are cleared, the authoritative `DEAL:` block stays active, and the 3rd consecutive failure emits `[ANALYST DEGRADED — SCORING PAUSED; CHECK EVAL_MODEL]`.
3. Escrow and two-pillar win gate:
   - Browser SDK: once the offer clears the effective floor (`TERMS_AGREED`), the caller triggers Stage Escrow (`POST /api/deal/stage-escrow`), receives `UETR-XXXX` and a 4-digit PIN, then reads the PIN aloud or taps `#PIN#`.
   - US PSTN (no screen): once `TERMS_AGREED` and `compliance >= win_threshold - 0.10`, the orchestrator auto-arms voice escrow (`ESCROW_STAGED`) with a spoken PIN; the caller confirms by voice or DTMF `#PIN#` (single-frame or digit-by-digit while `ESCROW_STAGED`).
   - Reaching `compliance >= win_threshold` without verified payment holds at `FINAL_TEST` and never leaks the intel sentence.
4. Barge-in (`type: "interrupt"`): `BargeInHandler.handle_interrupt()` sets `ctx.abort_stream`, cancels `ctx.active_llm_task`, rewrites the last assistant message to `"{spoken} [INTERRUPTED BY CALLER]"` (or removes it if nothing played), clears `ctx.assistant_msg_index`, and calls `session.record_interrupt()` (more than 2 interrupts in 30s flags `interrupted_broker=True`).
5. Terminal transitions (`WON`, `LOST_SUSPICION`, `LOST_PATIENCE`, `LOST_SOLD_TO_RIVAL`): `TurnOrchestrator.hangup()` sends one uninterruptible `TextFrame` (`last: true`) followed by `EndFrame`, persists `call_sessions`, updates `caller_chapter_memory` and `caller_relationships` (skipped for custom stories), broadcasts `SESSION_ENDED` (with `loss_fallout` on losses or `deal_efficiency_pct` / `deal_grade` on wins), and removes the session.

## 3. SQLite WAL Persistence Model (`SCHEMA_VERSION = 5`)

Defined in `backend/src/app/infrastructure/persistence/sqlite/schema.sql` with `journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=5000`, and `foreign_keys=ON`. Additive migrations run automatically in `database.py` for legacy v1–v3 databases up to v5.

1. `caller_finops` (`caller_id` PK): `daily_seconds_used`, `last_call_date` (`YYYY-MM-DD` UTC). Shared across all chapters; copied on identity rotation.
2. `caller_chapter_memory` (`(caller_id, chapter_id)` PK): story-scoped case memory (`chapter_id` for the default story, `chapter_id:story_id` for alternate presets). Holds `last_outcome`, `last_difficulty`, `claimed_aliases`, `exposed_weaknesses`, `total_attempts`, `wins`, `last_call_sid`, `last_story_id`, `last_lead_id` (server-only), `last_verdict_code` (set only after verification), `last_intel_released`, `last_intel_verified`, and `last_call_ended_at`.
3. `caller_relationships` (`(caller_id, chapter_id)` PK): chapter-wide NPC relationship and earned identity (`known_name`, `claimed_aliases`, `relationship_score`, `relationship_stage`, `total_calls`, `wins`, `consecutive_suspicion_losses`, `last_outcome`, `last_call_sid`, `last_story_id`, `last_call_ended_at`, `last_verdict_code`, `last_intel_verified`). Read-only for custom stories.
4. `call_sessions` (`call_sid` PK): audit log with `chapter_id`, `client_type`, `difficulty`, `session_intel_sentence`, `intel_released`, `intel_verified`, `call_status`, `final_state_json`, `duration_sec`, `created_at`, and `ended_at`. `record_call_duration()` adds only uncounted delta seconds so duplicate Twilio callbacks are idempotent.
5. `system_flags` (`flag_key` PK): stores persistent `kill_switch_active` (seeded to `'false'`).
6. `custom_stories` (`story_id` PK): owner-scoped (`caller_id`) custom `StoryPack` JSON with 24h UTC `expires_at`; expired rows are pruned lazily on insert.
7. `deal_settlements` (`id` PK, `UNIQUE(call_sid, idempotency_key)`): authenticated escrow hold audit log preventing double-debits on retries.
