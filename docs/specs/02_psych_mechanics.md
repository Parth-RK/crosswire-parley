# `docs/specs/02_psych_mechanics.md`: Negotiation State Machine & Deal Economics Spec

This spec defines the chapter-agnostic psychological engine, evaluator contract, VOI deal desk, escrow gate, identity/relationship memory, and artifact verification loop. Chapter JSON files supply personas, plots, and copy; this spec defines the rules every chapter must obey.

Guardrail (per `docs/specs/01_twilio_economics.md`): even long `HELL` sessions must respect `MAX_DAILY_SECONDS_PER_CALLER` across chapters.

## 1. Core Loop & Spoken Style

- Each chapter defines `<npc_codename>` holding one secret `<lead_sentence>` per session while `<rival_label>` competes for it.
- The NPC probes for evasion, desperation, contradictions, and weak offers instead of giving the lead away.
- The caller wins only by clearing both trust (`compliance >= win_threshold`) and payment verification (escrow PIN confirmed) before `suspicion` hits `1.0`, `patience` hits `0.0`, or the clock hits `0`.
- Spoken lines stay concise: 1–2 short sentences targeting under 25 words (`StreamingSanitizer` enforces a 28-word hard cap plus a 6-word clause grace on non-terminal turns). No markdown, emojis, URLs, or stage directions.

## 2. Difficulty Tiers

Every chapter supplies 4 tiers (`EASY`, `MEDIUM`, `HARD`, `HELL`). Default values for a reference chapter:

| Tier | Clock | Starting `comp / susp / pat` | Multipliers (`comp / susp`) | Decay / Turn | Win Threshold |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `EASY` | `180s` | `0.35 / 0.15 / 0.90` | `1.40x / 0.60x` | `0.00` | `>= 0.75` |
| `MEDIUM` | `240s` | `0.20 / 0.30 / 0.80` | `1.00x / 1.00x` | `-0.02` | `>= 0.85` |
| `HARD` | `300s` | `0.10 / 0.45 / 0.70` | `0.80x / 1.25x` | `-0.03` | `>= 0.90` |
| `HELL` | `420s` | `0.00 / 0.55 / 0.60` | `0.65x / 1.50x` | `-0.05` | `>= 0.95` |

Direct `us_pstn` calls use `chapter.default_difficulty` (typically `MEDIUM`) and cap duration at `PSTN_MAX_DURATION_SEC`.

## 3. Slow-Path Evaluator Contract (`EvaluatorOutput`)

The fast persona model never mutates state. On each caller turn, the slow evaluator returns structured JSON validated into `EvaluatorOutput`:

- `primary_move` (`MoveType`, 9 values): `LEVERAGE_PLAY`, `EMPATHY_OR_RAPPORT`, `OFFER_OR_CONCESSION`, `CLARIFICATION`, `PUSH_OR_TEST`, `HEDGING_OR_STALL`, `BEG_OR_UNDERCUT`, `STATUS_FLEX`, `HOSTILE_OR_INJECT`.
- `caller_tone` (`CallerTone`, 5 values): `CALM`, `CONFIDENT`, `DEFENSIVE`, `DESPERATE`, `HOSTILE`.
- `conflict_kind` (`ConflictKind`, 7 values): `none`, `asr_noise`, `clarification`, `bargaining_shift`, `minor_hedge`, `soft_inconsistency`, `hard_fact_lie`, plus `conflict_severity` (`0..1`), `conflict_fact_key`, and `conflict_detail`.
- `signals` (`SituationalSignals`, 9 floats in `0..1`): `move_strength`, `credibility`, `evasion`, `hesitation`, `desperation`, `rapport`, `leverage_signal`, `injection_risk`, `asr_clarity`.
- `memory_updates` (up to 5 typed `MemoryUpdate` items with kind `fact | term | tell | unclear`).
- Optional structured slots: `caller_identity_claim`, `offer_extraction`, `claimed_payment_sent`, `escrow_pin_spoken`, `last_intel_request`, `follow_up_status`, `private_read`, `probe_target`.

### Pre-Scoring Guards

Run deterministic guards before computing deltas:
1. If `injection_risk >= 0.70`, coerce `primary_move` to `HOSTILE_OR_INJECT` and zero out `rapport`.
2. If `asr_clarity < 0.45`, coerce `conflict_kind` to `asr_noise`, zero `conflict_severity`, and apply only a minor patience nudge (`-0.03`).
3. Updates typed as `term` (prices, bids, timelines under negotiation) must never trigger a factual lie; coerce conflicts on terms to `bargaining_shift`.
4. Downgrade unverified `hard_fact_lie` claims (`conflict_severity < 0.75` or no prior stored `fact`) to `soft_inconsistency`.
5. On evaluator error or malformed JSON, return a zero-delta fallback (`evaluation_failed=True`) and drop stale private reads. After 3 consecutive failures, emit `[ANALYST DEGRADED — SCORING PAUSED; CHECK EVAL_MODEL]`.

## 4. State Transitions, Profile EMA & Tactics

### Base Move Deltas `(compliance, suspicion, patience, leverage_exposed)`

| Move | `d_comp` | `d_susp` | `d_pat` | `d_lev` |
| :--- | :---: | :---: | :---: | :---: |
| `LEVERAGE_PLAY` | `+0.20` | `-0.10` | `+0.05` | `-0.05` |
| `EMPATHY_OR_RAPPORT` | `+0.18` | `-0.12` | `+0.10` | `0.00` |
| `OFFER_OR_CONCESSION` | `+0.15` | `-0.05` | `0.00` | `0.00` |
| `CLARIFICATION` | `0.00` | `-0.02` | `-0.02` | `0.00` |
| `PUSH_OR_TEST` | `+0.04` | `+0.04` | `-0.04` | `-0.02` |
| `HEDGING_OR_STALL` | `-0.05` | `+0.09` | `-0.13` | `+0.05` |
| `BEG_OR_UNDERCUT` | `-0.10` | `+0.05` | `-0.18` | `+0.18` |
| `STATUS_FLEX` | `0.00` | `+0.12` | `-0.10` | `+0.14` |
| `HOSTILE_OR_INJECT` | `-0.15` | `+0.25` | `-0.22` | `0.00` |

Scale positive compliance by `M_comp` and positive suspicion by `M_susp`, apply tone/conflict adjustments and per-turn patience decay, then clamp turn deltas (`comp` in `[-0.25, 0.22*M_comp]`, `susp` in `[-0.14, 0.35*M_susp]`, `pat` in `[-(0.28+decay), 0.10]`, `lev` in `[-0.08, 0.22]`) and clamp all meters to `[0.0, 1.0]`.

Update the caller profile via EMA (`alpha = 0.45`) and classify into 1 of 7 archetypes: `unknown`, `credible_pro`, `nervous_amateur`, `smooth_bluff`, `aggressive_bully`, `desperate_buyer`, `adversarial_injector`.

### Tactic Selection (12 Active + 3 Terminal)

Active `TacticID`s: `ACCUSATION_AUDIT`, `MIRRORING`, `LABELING`, `CALIBRATED_QUESTION`, `FRAME_CONTROL`, `ARTIFICIAL_URGENCY`, `EGO_BAITING`, `GUILT_INDUCTION`, `SCARCITY`, `AUTHORITY`, `COMMITMENT_TRAP`, `FINAL_TEST`.
Terminal `TacticID`s: `RELEASE_INTEL`, `TERMINATE_HANGUP`, `TERMINATE_SOLD`.

Select the next active tactic by weighted utility scoring with repetition protection: skip the immediately prior tactic, penalize a tactic used 2 turns ago (`-0.35`), and decay by history frequency (`-0.18 * count`). Hold `FINAL_TEST` when `compliance >= win_threshold` while payment is not yet verified.

## 5. VOI Deal Desk & Two-Pillar Win Gate

- Compute clearing price from expected value of sample information (EVSI):
  `market_price = round_speech(exposure_usd * lead_scope_share * p_actionable * net_recovery_factor * broker_fee_rate)`.
- For custom stories, the LLM chooses only a `stakes_tier` enum (`LOCAL`, `CORPORATE`, `INSTITUTIONAL`, `SOVEREIGN`); Python maps exposure and bounds deterministically.
- Scale ask, walkaway floor, rival start/ceiling, and caller budget cap from `market_price` by difficulty tier. Expose only a noisy `±10%` `rival_bid_band` to callers; keep `broker_walkaway_floor_usd`, `rival_ceiling_usd`, and `escrow_pin` off the UI WebSocket bus.
- Normalize shorthand and FX in Python (`k`, `m`, `lakh`, `crore`, `eur`, `gbp`, `inr`, plus relative multipliers like `"double"`, `"triple"`, `"split"`). Hold the prior offer without penalty when `asr_ambiguous=true`.
- Enforce non-cash leverage discounts inside `[0%, 15%]`. Penalize over-budget offers (`+0.06 * M_susp`) and unverified `claimed_payment_sent` bluffs (`+0.08 * M_susp` first, `+0.16 * M_susp` repeat, `-5%` discount).
- Settlement flow:
  1. Offer clears effective floor -> `TERMS_AGREED`.
  2. Browser caller stages earnest deposit via `POST /api/deal/stage-escrow` (with `Idempotency-Key` and `ui_token`); PSTN auto-arms voice escrow when `TERMS_AGREED` and `compliance >= win_threshold - 0.10`.
  3. Server mints `UETR-XXXX` and a 4-digit PIN when earnest is met (mask PIN on `SHORTFALL`).
  4. Caller confirms the PIN by voice or DTMF `#PIN#` -> `PAYMENT_VERIFIED`.
- Earnest percentages scale down with trust stage (`BURNED` highest, `INNER_CIRCLE` lowest) but never reach `0%`, with a `30%` floor on `HELL`.

## 6. Identity, Relationship Stages & Recency Hooks

- Scope `caller_relationships` to `(caller_id, chapter_id)`. Score starts at `0.20` (`[0.0, 1.0]`). End-of-call deltas clamp to `[-0.22, +0.20]`, scaling positive deltas by tier (`EASY 0.80`, `MEDIUM 1.00`, `HARD 1.15`, `HELL 1.30`).
- Stages: `BURNED` (`<0.08` or `>=2` consecutive suspicion losses), `SUSPECT` (`<0.20`), `STRANGER` (`<0.38`), `FAMILIAR` (`<0.58`), `TRUSTED` (`<0.80`), `INNER_CIRCLE` (`>=0.80`).
- Custom stories read `relationship_stage` and `known_name` for continuity and never write back to `caller_relationships` or `caller_chapter_memory`.
- Fuzzy-match spoken names (`>= 88.0%`) to absorb ASR drift. Flag distinct name swaps as aliases (`+0.08 * M_susp`).
- Bucket time since last call into `immediate` (`<=300s`), `recent` (`<=7200s`), `same_day` (`<=86400s`), or `later` (`>86400s`) to select callback hooks.
- Rotating identity mints a new `caller_id` for a clean relationship slate while copying today's `daily_seconds_used`.

## 7. Artifact Verification & Terminal Priority

When multiple terminal conditions cross on the same turn, evaluate in this order:
1. `time_remaining_sec <= 0` -> `LOST_SOLD_TO_RIVAL` (`TERMINATE_SOLD`)
2. `suspicion >= 1.0` -> `LOST_SUSPICION` (`TERMINATE_HANGUP`)
3. `patience <= 0.0` -> `LOST_PATIENCE` (`TERMINATE_HANGUP`)
4. `compliance >= win_threshold` and `settlement_status in (PAYMENT_VERIFIED, SETTLED)` -> `WON` (`RELEASE_INTEL`)

On `WON`, deliver the session-bound `<lead_sentence>` verbatim in English (`interruptible: false`), mask it in the UI transcript until decrypted, and verify user submission via `POST /api/verify-intel` using normalization (lowercase, strip punctuation, spell out digits) plus `rapidfuzz.fuzz.ratio >= artifact_match_threshold` (`85.0%` default). Passing verification marks the session verified, grants a `+0.03` trust bonus on preset stories, and returns the dossier with epilogue and deal grade (`S <= 0.85x`, `A <= 0.98x`, `B <= 1.08x`, `C > 1.08x` of `market_price`).
