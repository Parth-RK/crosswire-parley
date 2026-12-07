# Playing & Negotiation Strategy

You are calling an adversarial, stateful NPC—not a helpful assistant. The engine scores every turn deterministically on four hidden/live dimensions while an auction clock counts down to a rival buyer's deadline.

---

## 1. Ways to Connect

1. **Browser Companion UI (Recommended):**
   - Select a chapter (when multiple chapters are loaded) and a difficulty tier (`EASY`, `MEDIUM`, `HARD`, `HELL`).
   - Click **Start Interrogation** (`@twilio/voice-sdk` opens WebRTC audio directly to Twilio ConversationRelay).
   - Watch the live **Auction Clock**, **Psychological State** meters, **Active Tactic** badge, and **Memory Flags** update in real time over `/ws/ui/{caller_id}`.
2. **Direct US PSTN Dial-In:**
   - Call the configured Twilio US `+1` number directly from any phone.
   - PSTN dial-ins default to `MEDIUM` difficulty (capped at `PSTN_MAX_DURATION_SEC`, default `240s`).
3. **Local CLI Simulator (`$0.00`, no Twilio required):**
   - Run `python -m app.interfaces.cli.harness --chapter the_broker --difficulty HELL` (add `--offline` if you have no LLM API key).

---

## 2. The Four State Dimensions

All values are clamped to `[0.0, 1.0]`:

| Metric | Goal / Danger | How It Moves |
| :--- | :--- | :--- |
| **Compliance** | Push to `win_threshold` (`0.75`–`0.95` by tier) to trigger `RELEASE_INTEL`. | Rises on `STRONG_LEVERAGE` (`+0.20 * M_comp`), `TACTICAL_EMPATHY` (`+0.18 * M_comp`), and `CONCRETE_OFFER` (`+0.15 * M_comp`). Drops on stalling, begging, hostility, or contradictions. |
| **Suspicion** | Hits `1.00` → instant `LOST_SUSPICION` hangup. | Spikes on `HOSTILE_OR_INJECT` (`+0.25 * M_susp`), `FLEX_STATUS` (`+0.12 * M_susp`), `VAGUE_OR_STALL` (`+0.10 * M_susp`), and especially contradictions (`+0.30 * M_susp`). Drops when you show tactical empathy (`-0.12`) or real leverage (`-0.10`). |
| **Patience** | Hits `0.00` → instant `LOST_PATIENCE` hangup. | Drains heavily when you stall (`-0.15`), beg (`-0.20`), or act hostile (`-0.25`), plus passive per-turn decay on `MEDIUM` (`-0.02`), `HARD` (`-0.03`), and `HELL` (`-0.05`). |
| **Leverage Exposed** | Tracked in your post-call Dossier vulnerability report. | Rises when you beg (`+0.20`), flex without proof (`+0.15`), sound desperate (`+0.15`), or contradict yourself (`+0.10`). |

> **Terminal Priority Order:** If multiple thresholds cross on the same turn, the engine resolves in strict order: `time_remaining_sec <= 0` (`LOST_SOLD_TO_RIVAL`) → `suspicion >= 1.0` (`LOST_SUSPICION`) → `patience <= 0.0` (`LOST_PATIENCE`) → `compliance >= win_threshold` (`WON`).

---

## 3. Difficulty Tiers (`The Broker`)

| Tier | Clock | Starting `comp / susp / pat` | Multipliers (`comp / susp`) | Decay / Turn | Win Threshold |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`EASY`** | `03:00` (`180s`) | `0.35 / 0.15 / 0.90` | `1.40x / 0.60x` | `0.00` | `>= 0.75` |
| **`MEDIUM`** | `04:00` (`240s`) | `0.20 / 0.30 / 0.80` | `1.00x / 1.00x` | `-0.02` | `>= 0.85` |
| **`HARD`** | `05:00` (`300s`) | `0.10 / 0.45 / 0.70` | `0.80x / 1.25x` | `-0.03` | `>= 0.90` |
| **`HELL`** | `07:00` (`420s`) | `0.00 / 0.55 / 0.60` | `0.65x / 1.50x` | `-0.05` | `>= 0.95` |

---

## 4. Tactics & How to Counter Them

The Slow evaluator classifies your utterance (`caller_intent`, `caller_tone`, `contradiction_detected`, `new_memory_flags`) and the deterministic tactic tree selects the NPC's next pressure move:

| Tactic | Why It Fired | Winning Counter |
| :--- | :--- | :--- |
| **`COMMITMENT_TRAP`** | You contradicted an earlier claim stored in `memory_flags` (e.g., `"solo"` then `"partner"`). | Own or reconcile the discrepancy immediately with concrete terms; never double down on a lie. |
| **`FRAME_CONTROL`** | You tried to interrogate, issue commands, or prompt-inject (`HOSTILE_OR_INJECT`). | Drop threats/injections; acknowledge their frame and anchor on specific deal value. |
| **`ARTIFICIAL_URGENCY`** | `<= 60s` left on the clock or `patience <= 0.35`. | Do not panic or beg. Deliver a concise, decisive offer with clear settlement terms. |
| **`FINAL_TEST`** | Your compliance is within `0.15` of `win_threshold`. | Give one consistent, concrete closing reason that protects the NPC's downside. |
| **`EGO_BAITING`** | You flexed status/authority without proof (`FLEX_STATUS`). | Ignore the bait; stop name-dropping and state verifiable terms. |
| **`GUILT_INDUCTION`** | You asked for a discount or freebie (`BEG_OR_DISCOUNT`). | Validate their risk (*tactical empathy*) and offer fair compensation instead of pleading. |
| **`MIRRORING` / `LABELING`** | You rambled (`VAGUE_OR_STALL`) or sounded defensive/desperate. | Answer directly in one or two calm sentences with concrete numbers/timelines. |
| **`ACCUSATION_AUDIT` / `SCARCITY` / `AUTHORITY` / `CALIBRATED_QUESTION`** | Proactive baseline pressure rotation. | Label the NPC's risk calmly, stay consistent with prior claims, and make a concrete offer. |

### Mechanical Rules to Keep in Mind

- **Barge-In Truncation:** You can interrupt the NPC mid-sentence at any time. The engine records only what actually played (`utteranceUntilInterrupt`) into conversation history—never unsent tokens. However, interrupting **more than twice in 30 seconds** flags you for aggressive evaluator scrutiny.
- **Idle Silence:** `15s` of dead air triggers an in-character warning; `30s` hangs up as `LOST_PATIENCE`.
- **Multilingual Code-Switching:** `language="multi"` lets you switch languages mid-call (e.g., English ↔ Hindi/Hinglish/Spanish); on `WON`, `RELEASE_INTEL` always switches back to **verbatim English** so you can type it into the Decrypt Terminal.
- **DTMF Probes (Browser UI / US PSTN):** `*` forces the NPC to snap exact seconds remaining; `#` checks rival buyer status; `0`–`9` annoys the NPC (`patience -= 0.03`).
- **Returning-Caller Memory:** Your outcomes, aliases, and exposed weaknesses persist per `(caller_id, chapter_id)` in SQLite. Getting hung up on for suspicion (`LOST_SUSPICION`) starts your next attempt on that chapter with `+0.10` suspicion and a Turn-0 callback taunt. Use **New Identity** in the UI to rotate your browser UUID if you want a clean slate.

---

## 5. Win Payoff & Decrypt Terminal

When `compliance >= win_threshold`, the NPC drops hostility and speaks the session's unique artifact sentence (marked `interruptible: false` so you cannot accidentally talk over your own win).

1. Type what you heard into the **Decrypt Intel** terminal (`POST /api/verify-intel`).
2. The verifier normalizes case, punctuation, `&` → `and`, and numbers → words (`"pier 9"` == `"pier nine"`), passing at **`>= 85.0%`** Levenshtein similarity (`rapidfuzz.fuzz.ratio`).
3. Passing unlocks the **Psychological Dossier** modal showing your completion time, tactics survived, top vulnerability, and next recommended difficulty tier.
