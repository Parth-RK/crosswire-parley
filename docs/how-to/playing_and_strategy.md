# Playing & Negotiation Strategy

The NPC is an adversarial, stateful negotiator. Every turn is scored in Python across four psychological meters, a Value-of-Information (VOI) deal desk, and a persistent relationship record. Examples below use Chapter 1: The Broker ([`chapters/the_broker.json`](../../chapters/the_broker.json), `v1.5`).

## 1. Ways to Connect

1. Browser Companion UI: pick a chapter, choose a preset story (or click `+ Custom` to generate a one-shot plot), select a tier (`EASY` to `HELL`), and start the call. You get live meters, the Deal Desk, the transcript log, and one-click escrow staging.
2. Direct US PSTN Dial-In: call the configured Twilio `+1` number. PSTN calls default to `MEDIUM` (capped at `PSTN_MAX_DURATION_SEC`, default `240s`). Escrow staging auto-arms a spoken 4-digit release PIN once your offer clears the floor and trust nears the threshold.
3. Local CLI Simulator (PowerShell, from `backend/`):

   ```powershell
   .\.venv\Scripts\activate
   $env:PYTHONPATH="src"; python -m app.interfaces.cli.harness --chapter the_broker --difficulty HELL --offline
   ```

   Drop `--offline` when an LLM API key or local Ollama server is configured.

## 2. The Four Psychological Meters

All values stay clamped to `[0.0, 1.0]`:

| Metric | Goal / Danger | How It Moves |
| :--- | :--- | :--- |
| Compliance | Reach `win_threshold` (`0.75`–`0.95` by tier) and verify escrow payment to unlock `RELEASE_INTEL`. | Rises on `LEVERAGE_PLAY` (`+0.20 * M_comp`), `EMPATHY_OR_RAPPORT` (`+0.18 * M_comp`), and `OFFER_OR_CONCESSION` (`+0.15 * M_comp`), scaled by `move_strength` and `credibility`. Drops on hedging, begging, hostility, or factual lies. |
| Suspicion | Hits `1.00` for an instant `LOST_SUSPICION` hangup. | Spikes on `HOSTILE_OR_INJECT`, `STATUS_FLEX`, `HARD_FACT_LIE` (`+0.30 * sev * M_susp`), unverified payment bluffs (`+0.08`, then `+0.16`), and name swaps (`+0.08`). Drops on calm rapport and credible leverage. |
| Patience | Hits `0.00` for an instant `LOST_PATIENCE` hangup. | Drains on stalling, begging, hostility, lowball offers below the rival band, and passive per-turn decay (`MEDIUM -0.02`, `HARD -0.03`, `HELL -0.05`). |
| Leverage Exposed | Tracked in your Dossier vulnerability report. | Rises on begging, unproven status flexing, desperation, hesitation, or repeat payment bluffs. |

Terminal priority order when thresholds cross on the same turn: `time_remaining_sec <= 0` (`LOST_SOLD_TO_RIVAL`) -> `suspicion >= 1.0` (`LOST_SUSPICION`) -> `patience <= 0.0` (`LOST_PATIENCE`) -> `compliance >= win_threshold` with verified payment (`WON`).

## 3. Difficulty Tiers (The Broker)

| Tier | Clock | Starting `comp / susp / pat` | Multipliers (`comp / susp`) | Decay / Turn | Win Threshold |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `EASY` | `03:00` (`180s`) | `0.35 / 0.15 / 0.90` | `1.40x / 0.60x` | `0.00` | `>= 0.75` |
| `MEDIUM` | `04:00` (`240s`) | `0.20 / 0.30 / 0.80` | `1.00x / 1.00x` | `-0.02` | `>= 0.85` |
| `HARD` | `05:00` (`300s`) | `0.10 / 0.45 / 0.70` | `0.80x / 1.25x` | `-0.03` | `>= 0.90` |
| `HELL` | `07:00` (`420s`) | `0.00 / 0.55 / 0.60` | `0.65x / 1.50x` | `-0.05` | `>= 0.95` |

## 4. Deal Desk, Budget & Escrow Settlement

Prices derive from expected value of sample information (EVSI) for each story's `exposure_usd` (`09 Meridian` / `meridian_clearing`: `$14M` -> `$400k` market clearing price; `14 Ghost Manifest` / `ghost_manifest`: `$6M` -> `$180k`). Custom plots map `stakes_tier` in Python (`LOCAL` `$500k` -> `$14k`, `CORPORATE` `$5M` -> `$140k`, `INSTITUTIONAL` `$12M` -> `$330k`, `SOVEREIGN` `$25M` -> `$700k`).

- Two-pillar win gate: both Trust (`compliance >= win_threshold`) and Escrow (`PAYMENT_VERIFIED`) must clear. If trust clears first, the NPC holds at `FINAL_TEST` until you stage and verify escrow.
- Offer rules:
  - Bids are tracked separately from fixed facts, so raising a bid (`$280k` -> `$340k`) counts as normal bargaining, never a lie.
  - Bids above your budget cap are rejected and add mild suspicion (`+0.06 * M_susp`).
  - Claiming payment already arrived before staging escrow is blocked as cheap talk (`+0.08 * M_susp` first time, `+0.16 * M_susp` on repeat).
  - Garbled speech-to-text numbers (`"$20.20 20,000"`) set `asr_ambiguous=true` and hold your prior offer with no lie penalty.
  - Verified shorthand examples: `"420 k"` -> `$420k`, `"0.42 m"` -> `$420k`, `"4 lakh"` -> `$5k` (`100,000 / 84` FX), `"double"` on `$240k` -> `$480k`, `"triple"` on `$240k` -> `$720k`, `"split"` `$240k/$480k` -> `$360k`.
- Non-cash leverage discount (`0%–15%`): strong `LEVERAGE_PLAY` (`+4%`), credible `EMPATHY_OR_RAPPORT` (`+3%`), and answering callback follow-ups (`+3%`) lower the NPC's effective floor. Lies, name swaps, and repeat payment bluffs remove `-5%`.
- Closing with escrow:
  1. Once your offer clears the effective floor, status moves to `TERMS AGREED`.
  2. In the browser UI, click Stage Escrow (shows the earnest amount, calling `POST /api/deal/stage-escrow`). The server returns a `UETR-XXXX` reference and a 4-digit PIN.
  3. Read the 4-digit PIN aloud or tap `#PIN#` on the DTMF keypad to flip `PAYMENT_VERIFIED` and trigger `RELEASE_INTEL`.
  4. On `WON`, the dossier grades your deal efficiency against `market_clearing_price`: `S <= 0.85x`, `A <= 0.98x`, `B <= 1.08x`, `C > 1.08x`. On `09 Meridian` (`$400k` market price), that equals `S <= $340k`, `A <= $392k`, `B <= $432k`, `C > $432k`.

## 5. Persistent Relationship, Identity & Callbacks

- Trust stages (`BURNED` -> `SUSPECT` -> `STRANGER` -> `FAMILIAR` -> `TRUSTED` -> `INNER_CIRCLE`): earned across preset calls via clean conduct, rapport, credibility, name consistency, and decrypt completion (`+0.03`). Higher stages give small bounded starting offsets and lower required upfront earnest deposits (never `$0`, and `HELL` stays `>= 30%`).
- Earning your name: once rapport is steady, the NPC may ask what name to keep on file. Giving the same name on later calls builds continuity (fuzzy-matched for ASR drift). Giving a different name logs an alias and adds `+0.08 * M_susp`.
- Immediate callbacks: calling back within 5 minutes (`immediate`) or 2 hours (`recent`) changes the greeting:
  - Verified win: asks lightly how the lead held up.
  - Unverified win: refuses to repeat the last call's sentence until you decrypt it.
  - Recent loss: acknowledges the quick redial.
- Custom plots read your earned name and relationship stage for continuity, without writing back to trust or case memory.
- Identity rotation (`New Identity` button in the UI) mints a fresh browser `caller_id` for a clean relationship slate while copying today's FinOps talk-time quota.

## 6. Tactics & Counters

| Tactic | Why It Fired | Counter |
| :--- | :--- | :--- |
| `COMMITMENT_TRAP` | Direct conflict with a fixed fact (`HARD_FACT_LIE`). | Reconcile the contradiction plainly; do not double down. |
| `FRAME_CONTROL` | Hostility, commands, or prompt injection (`HOSTILE_OR_INJECT`). | Drop meta-commands and bring real terms. |
| `ARTIFICIAL_URGENCY` | `<= 60s` left or `patience <= 0.35`. | Give one crisp offer with clear escrow timing. |
| `FINAL_TEST` | Near `win_threshold`, or trust cleared waiting on escrow. | Stage escrow or read/tap your 4-digit release PIN. |
| `EGO_BAITING` | Unproven name-dropping (`STATUS_FLEX`). | Stop flexing and offer concrete terms. |
| `GUILT_INDUCTION` | Pleading or lowballing (`BEG_OR_UNDERCUT`). | Validate their risk and meet a fair number. |
| `MIRRORING` / `LABELING` | Hedging, rushing, or nervous phrasing (`HEDGING_OR_STALL`). | Answer directly in one or two calm sentences. |
| `ACCUSATION_AUDIT` / `SCARCITY` / `AUTHORITY` / `CALIBRATED_QUESTION` | Active baseline pressure rotation. | Stay consistent, address the specific gap, and move your offer cleanly. |

## 7. Practical Controls

- Barge-in: interrupting cuts off the stream and logs only what actually played (`utteranceUntilInterrupt`). More than 2 interrupts in 30 seconds flags you for stricter scoring (`interrupted_broker=True`).
- Idle silence: `15s` warns; `30s` hangs up as `LOST_PATIENCE`.
- Code-switching: speak any language during negotiation; `RELEASE_INTEL` always switches to verbatim English for decryption.
- DTMF keypad: `*` asks exact seconds left; `#` checks line two when idle; `0`–`9` drains patience (`-0.03`). While `settlement_status == "ESCROW_STAGED"`, tapping `#` starts a `#PIN#` buffer so single-digit taps verify your 4-digit release PIN instead of draining patience.
- Decrypt Terminal: after `WON`, type the sentence you heard into `Decrypt Intel` (`POST /api/verify-intel`). Numbers spell out automatically (`"the red ledger is buried under pier 9 at midnite"` vs. `"The red ledger is buried under Pier Nine at midnight."` scores `97.1%` and passes the `>= 85.0%` threshold).
