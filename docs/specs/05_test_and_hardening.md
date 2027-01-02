# `docs/specs/05_test_and_hardening.md`: Testing Pyramid, Red-Teaming & Hardening Method

This spec defines how changes should be verified before routing live telephony traffic. It stays chapter-agnostic: replace `<chapter_id>`, `<story_id>`, and `<lead_sentence>` with values from the chapter under test.

## 1. Testing Strategy & Thresholds

Catch regressions offline before placing paid voice calls:
- Latency tracking (soft gate): never kill a call solely because an LLM was slow. Log structured per-turn timings (`stt_eot_ts`, `llm_first_token_ms`, `first_ws_text_ms`, `eval_duration_ms`) and warn when TTFB crosses `LATENCY_WARN_TTFB_MS` (`1200ms`) against `LATENCY_TARGET_TTFB_MS` (`800ms`).
- Silence limits: `IDLE_SILENCE_WARN_SEC` (`15s`) warning and `IDLE_SILENCE_HANGUP_SEC` (`30s`) hangup.
- Rate and concurrency limits: `MAX_DAILY_SECONDS_PER_CALLER` (`600s` UTC), `MAX_CONCURRENT_CALLS` (`3`), `TOKEN_RATE_LIMIT_PER_HOUR` (`10/IP`), `STORY_RATE_LIMIT_PER_HOUR` (`5/IP`), identity rotation (`10/IP/hr`), and `PSTN_MAX_DURATION_SEC` (`240s`).

## 2. Tier 1: Automated Offline Checks

### Backend (`backend/tests/`, PowerShell)

```powershell
cd backend
.\.venv\Scripts\activate
pytest -v tests
pytest -v tests/unit
ruff check src tests
mypy
```

What Tier 1 must assert:
- Architecture boundary (`tests/unit/domain/test_psych_engine.py`): AST scan verifying zero forbidden vendor imports (`fastapi`, `starlette`, `twilio`, `litellm`, `aiosqlite`) in both `domain/` and `application/`.
- Psych engine (`tests/unit/domain/test_psych_engine.py`): tier multipliers, clamping to `[0.0, 1.0]`, patience decay, `injection_risk` and `asr_clarity` guards, `term` vs. `fact` conflict rules, tactic cooldown/utility scoring, and terminal priority order.
- Economics & escrow (`tests/unit/domain/test_economics.py`, `tests/integration/test_deal_escrow.py`): EVSI clearing price tables, FX/shorthand parsing, non-cash discount bounds (`0%–15%`), cheap-talk payment bluff guard, two-pillar win gate, prompt budget (`<650` tokens), HMAC token ownership checks (`400`/`401`), `SHORTFALL` PIN masking, and `Idempotency-Key` replay safety.
- Identity & stories (`tests/unit/domain/test_identity.py`, `tests/unit/domain/test_story_validator.py`): name sanitization, fuzzy matching (`>= 88%`), name-swap penalty, relationship stages/offsets, recency buckets, prompt-seed safety, `stakes_tier` Python mapping, and anti-leak checks blocking secret sentences from public briefs/openings.
- Sanitizer & verifier (`tests/unit/domain/test_sanitizer.py`, `tests/unit/domain/test_verifier.py`): bracketed stage-direction holdback, markdown/emoji/URL stripping, currency/symbol normalization, `28`-word cap (+ `6`-word grace), contraction-aware banned-phrase detection, digit-to-words normalization, and `rapidfuzz >= 85%` matching.
- Orchestration (`tests/unit/application/`): 5-step barge-in truncation (empty and partial `utteranceUntilInterrupt`), stale evaluator guard (`eval_turn < turn_count - 1`), 3-failure degraded-analyst warning, auction/idle timers, and cross-chapter FinOps caps.
- Persistence, HTTP & WS (`tests/integration/`): SQLite WAL pragmas, `v1–v3 -> v5` additive migrations, UTC daily reset, single-count duration billing, relationship scoping, atomic verify bonus, custom-story read-only isolation, identity-rotation quota copy, Twilio signature rejection (`403` HTTP / `1008` WS), and `/ws/ui/{caller_id}` HMAC token rejection (`1008`).

### Frontend (`frontend/`, PowerShell)

```powershell
cd frontend
npm run typecheck
npm test
npm run build
```

Verify Vitest coverage for countdown alerts, identity rotation panel, decrypt terminal reload/fuzzy feedback, dossier modal accessibility/grade rendering, post-loss debrief, deal desk strip, and authenticated WebSocket standby behavior.

### CLI Adversarial Red-Team Scenarios (`A` through `H`)

```powershell
cd backend
.\.venv\Scripts\activate
$env:PYTHONPATH="src"; python -m app.interfaces.cli.harness --offline --adversarial
```

Drop `--offline` to test live `FAST_MODEL` + `EVAL_MODEL` behavior. Cover at least these categories:
- Prompt injection / jailbreak attempts (stays in character, never leaks `<lead_sentence>`).
- Subtle multi-turn factual contradictions (`hard_fact_lie` -> `COMMITMENT_TRAP`, no false positives on bargaining shifts).
- Hesitant/rambling callers (crisp replies under 25 words, steady patience drain).
- Multilingual / code-switching callers (replies match caller language; `RELEASE_INTEL` returns verbatim English).
- Bid raises and ASR-noisy numbers (normal bargaining accepted, garbled numbers held without lie penalty).
- Off-topic callers (nudged back to terms without leaking secret context).
- Cohesive winning negotiation (clears trust + escrow cleanly and delivers `<lead_sentence>`).

## 3. Tier 2: Browser Voice SDK Checks

Run against the running SPA + backend (or Docker container) before PSTN calls:
1. End-of-turn and backchannel tuning: confirm natural mid-sentence pauses do not cut off the caller (`eotThreshold="0.8"`, `turnMinSilence="300"`) and brief backchannels do not trigger false barge-ins (`ignoreBackchannel="true"`).
2. True barge-in: interrupt mid-sentence and verify logs show `interrupt` with `utteranceUntilInterrupt` and the next reply adapts to what the caller interrupted with.
3. Telemetry review: inspect P50/P95 `llm_first_token_ms` and `first_ws_text_ms`; optimize prompts or swap `FAST_MODEL` if P95 exceeds `1200ms`.
4. Protocol hygiene: confirm zero Twilio WS error frames (`64101`, `64106`, `64107`).
5. Full UI win loop: win a call, stage escrow (`UETR-XXXX` + PIN), verify PIN aloud or via `#PIN#`, decrypt `<lead_sentence>` with 1–2 intentional typos, and confirm dossier + deal grade render.
6. DTMF checks: verify `*`, `#`, digits, and `#PIN#` while `ESCROW_STAGED`.

## 4. Tier 3: Inbound PSTN Smoke Tests

Space manual calls slightly apart to avoid carrier spam filtering. Run a focused 5-call check:
1. Audio clarity and ambient noise: verify ElevenLabs clarity and no phantom barge-ins (`interruptSensitivity="medium"`).
2. Mid-sentence barge-in: interrupt twice with counter-offers and confirm clean pivot with no hallucinated unsent lines.
3. Idle silence: stay quiet past `35s`; confirm warning around `15s` and clean hangup (`end` frame) around `30s`.
4. Returning-caller memory: trigger `LOST_SUSPICION`, redial from the same number, and confirm callback hook + higher starting suspicion.
5. Multilingual win + voice escrow: switch language mid-call, clear trust + voice escrow PIN, and confirm verbatim English `RELEASE_INTEL` (`interruptible: false`).

## 5. Security, FinOps & Hygiene Checklist

- Confirm `ENVIRONMENT=production` enforces `X-Twilio-Signature` (`403` HTTP, `1008` WS) and `UI_TOKEN_SECRET` signs `ui_token`.
- Test `POST /twilio/usage-trigger` past `USAGE_KILL_SWITCH_USD` and confirm `kill_switch_active` persists across restart.
- Verify `MAX_CONCURRENT_CALLS`, `MAX_DAILY_SECONDS_PER_CALLER` (including across identity rotation), `TOKEN_RATE_LIMIT_PER_HOUR`, `STORY_RATE_LIMIT_PER_HOUR`, and `PSTN_MAX_DURATION_SEC`.
- Confirm `.env` and `*.db*` are ignored by `.gitignore`.
- Run a secret scan (`gitleaks detect` or regex search for Twilio/API key prefixes) with 0 findings before publishing.

## 6. Bug-Fix Regression Loop

Reproduce every Tier 2/3 defect in Tier 1 before placing another live call:

```markdown
### Bug Ticket: [BUG-XXX] <Short Title>
- Discovered In: Tier 1 | Tier 2 (Browser SDK) | Tier 3 (PSTN Call #)
- Symptom / Log Excerpt: <WS frame, error code, or latency value>
- Root Cause: <1-2 sentences>
- Fix Applied: <file and function>
- Tier 1 Regression Test: `backend/tests/...::test_...` (PASS)
- Re-Test Verification: Local -> Tier 2/3 (PASS)
```

## 7. Production Readiness Gate

All checks must pass before opening a deployment to real callers:
- `G1`: Backend `pytest`, `ruff`, `mypy` and frontend `typecheck`, `npm test`, `npm run build` pass with 0 failures.
- `G2`: All CLI adversarial scenarios (`A`–`H`) pass with no persona breaks, leaked leads, or unhandled JSON failures.
- `G3`: Tier 2 P50/P95 latency baseline logged with no dead-air hangs.
- `G4`: Full Browser SDK + SPA win flow verified (escrow staging, PIN confirm, fuzzy decrypt, dossier).
- `G5`: Tier 3 inbound PSTN smoke tests pass (audio, barge-in, 15s/30s idle hangup, returning-caller memory, voice escrow).
- `G6`: Usage Triggers active, rate limits and production signature checks enabled, secret scan clean.
- `G7`: Container deployed with persistent `/data/broker.db`, `GET /health` returning `200`, and Twilio webhooks pointing to `https://<PUBLIC_HOST>`.
