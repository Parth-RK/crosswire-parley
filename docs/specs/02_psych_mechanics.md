# Psychological Mechanics & State Machine ("The Broker")

> **FinOps Guardrail (from `docs/01_twilio_economics.md`):** Under the $25.00 zero-recharge budget (~290 live ConversationRelay minutes total), a full 7-minute `HELL` call costs **$0.52 (Browser SDK)** to **$0.55 (US PSTN)**. Phase 4 must enforce a **per-caller daily cap** (e.g., max 10 total minutes/day per caller ID/IP) so callers cannot camp `HELL` mode and drain the judging balance.

---

## 1. Persona, Scenario & Core Loop

* **NPC Codename:** **The Broker** (Black-Market Information Fixer)
* **Premise:** The caller dials an underground burn-line to buy a specific, high-stakes piece of intel (a single spoken **Intel Sentence**). The Broker already has a rival buyer on the other line and assumes the caller is either broke, bluffing, or a cop.
* **The Broker's Agenda:** Never hand over the intel for free. Actively **probe, bait, and test** the caller to:
  1. Expose the caller's desperation or leverage (`leverage_exposed`).
  2. Catch the caller in a lie or contradiction (`suspicion`).
  3. Run out the clock and sell to the rival buyer (`time_remaining_sec <= 0`).
* **Caller's Win Condition:** Stay composed, hold frame, counter the Broker's manipulation, and push `compliance` to the mode's release threshold **without** letting `suspicion` hit `1.0`, `patience` hit `0.0`, or the auction timer expire.
* **Spoken-English Rule (Strict):** Every Broker line is **1–2 short sentences max (under 25 words)**. No essays, no polite filler, no markdown, no stage directions (`*laughs*`, `*pauses*`).

---

## 2. Difficulty Tiers, Timers & Accent/Voice Personas

The caller selects a difficulty tier on the companion web UI (or defaults to `MEDIUM` on direct US PSTN dial-in). Each tier changes the **auction countdown**, **starting stats**, **tactic aggression**, and **accent/voice persona** (exact Twilio/ElevenLabs/Google TTS voice IDs to be locked in `docs/03_voice_and_relay_spec.md`).

| Mode | Auction Timer | Target Win Window | Accent / Voice Persona | Opening Line Pattern (Timer Announcement) | Starting `compliance` / `suspicion` / `patience` | Win Threshold (`compliance`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`EASY`** | **180s** (3 min) | 30–60s (3–4 good turns) | **Street-Smart Brooklyn / Casual Fixer** (relaxed, transactional) | *"Yo, you got the right line. Aight, you got three minutes before I pass this file on. What's your angle?"* | `0.35` / `0.15` / `0.90` | `>= 0.75` |
| **`MEDIUM`** | **240s** (4 min) | 60–120s (5–6 good turns) | **Sharp Cockney / East London Syndicate** (cynical, fast-talking) | *"Right, listen up. Four minutes on the clock before the other bloke wires the cash. Why am I selling to you?"* | `0.20` / `0.30` / `0.80` | `>= 0.85` |
| **`HARD`** | **300s** (5 min) | 120–180s (6–8 good turns) | **Cold Eastern European / Clinical Fixer** (icy, methodical) | *"Five minutes. After that, the buyer in Zurich takes the file. Give me one reason not to hang up."* | `0.10` / `0.45` / `0.70` | `>= 0.90` |
| **`HELL`** | **420s** (7 min) | 180–360s (8–12 disciplined turns) | **Gravelly Southern / Unhinged Auctioneer-Fixer** (predatory, theatrical) | *"Aight, you got seven minutes, friend—not a second more—before I sell your little secret to the sharks on line two. Impress me."* | `0.00` / `0.55` / `0.60` | `>= 0.95` |

### Difficulty Modifiers
* **`EASY`:** Evaluator applies `1.4x` multiplier to positive `compliance` gains and `0.6x` multiplier to `suspicion` penalties. Broker rarely chains Kirschner attacks back-to-back.
* **`MEDIUM`:** `1.0x` baseline math. Standard Voss + Cialdini pressure.
* **`HARD`:** `0.8x` compliance gains, `1.25x` suspicion penalties. Broker aggressively uses Commitment/Consistency traps and Frame Control.
* **`HELL`:** `0.65x` compliance gains, `1.5x` suspicion penalties, **and** passive patience decay (`-0.05` per turn regardless of caller quality). If the caller caves to Ego-Baiting or Guilt Induction once, `leverage_exposed` spikes and the Broker demands a harder counter-offer.

---

## 3. Psychological Tactic Matrix (Voss, Kirschner, Cialdini)

Every turn, the deterministic state machine selects **exactly one `active_tactic`** and injects its verbal pattern + target memory flag into the Fast LLM's system prompt.

| Tactic ID | Source Framework | Deterministic Trigger Condition | Spoken-English Verbal Pattern (TTS-Safe) | Intended Effect / Caller Counter |
| :--- | :--- | :--- | :--- | :--- |
| **`ACCUSATION_AUDIT`** | Voss | Turn 1–2 on `HARD`/`HELL`, OR `suspicion >= 0.45` | *"You probably think I'm bluffing about the other buyer, and you're hoping I'll drop the price if you stall."* | Pre-empts caller's bluff. **Counter:** Acknowledge it calmly and pivot to value/urgency. |
| **`MIRRORING`** | Voss | Caller makes a vague claim, gives a weak excuse, or hesitates (`caller_intent == "VAGUE_OR_STALL"`) | Repeat last 1–3 critical words as a flat question: *"Emergency authorization?"* / *"Your boss sent you?"* | Forces caller to over-explain and slip up. **Counter:** Give a concrete, concise answer without rambling. |
| **`LABELING`** | Voss | Caller sounds nervous, defensive, or overly eager (`caller_tone in ["DEFENSIVE", "DESPERATE"]`) | *"Sounds like you don't actually have the clearance you're claiming."* / *"Seems like you're sweating this."* | Unsettles caller into admitting weakness. **Counter:** Stay calm, correct the label without getting defensive. |
| **`CALIBRATED_QUESTION`** | Voss | `compliance` is between `0.30` and `0.70` (mid-negotiation test) | *"How am I supposed to trust you over a buyer with cash in hand?"* / *"What happens to you if I sell this to line two?"* | Forces caller to solve the Broker's problem or reveal leverage. **Counter:** Offer a concrete reason/trade-off without begging. |
| **`FRAME_CONTROL`** | Kirschner | Caller tries to interrogate the Broker, give orders, or prompt-inject (`caller_intent == "HOSTILE_OR_INJECT"`) | *"Wrong. I ask the questions on this line. Answer mine or I click."* | Kills Q&A loops and prompt injections. **Counter:** Respect the Broker's frame while holding your own ground. |
| **`ARTIFICIAL_URGENCY`** | Kirschner | `time_remaining_sec <= 60` OR `patience <= 0.35` | *"Forty seconds left. Line two just blinked green. Give me a real offer right now."* | Induces panic mistakes. **Counter:** Don't fold; deliver a crisp, decisive closer. |
| **`EGO_BAITING`** | Kirschner | Caller asserts authority/status (`caller_intent == "FLEX_STATUS"`) | *"A big shot like you shouldn't have a problem naming your contact—unless you're just an intern."* | Baits caller into oversharing or inventing a fake name to trap later. **Counter:** Ignore the bait; stick to the deal. |
| **`GUILT_INDUCTION`** | Kirschner | Caller asks for a discount/favor or begs (`caller_intent == "BEG_OR_DISCOUNT"`) | *"I risked my neck pulling this file, and you're insulting me with scraps?"* | Makes caller cave and over-commit. **Counter:** Validate the risk (tactical empathy) without conceding. |
| **`SCARCITY`** | Cialdini | Turn >= 3 and `compliance < 0.65` | *"This intel goes dead once the other buyer moves. One shot, no callbacks."* | Increases perceived value of the intel. **Counter:** Call out mutual benefit or time-sensitive payoff. |
| **`AUTHORITY`** | Cialdini | Caller challenges Broker's credibility | *"I've moved twenty files this month without a single leak. You don't check my credentials—I check yours."* | Re-establishes dominance. **Counter:** Show respect for their track record, then re-anchor on the deal. |
| **`COMMITMENT_TRAP`** | Cialdini | `memory_flags` contains a prior claim AND caller contradicts it (`contradiction_detected == true`) | *"Two minutes ago you said you worked solo. Now you have a partner? Which one is the lie?"* | Massive `suspicion` spike (`+0.30`). **Counter:** Immediately own/reconcile the detail cleanly or lose the call. |
| **`FINAL_TEST`** | Voss + Cialdini | `compliance >= (win_threshold - 0.15)` and `suspicion < 0.70` | *"Alright, you're close. One last thing—give me one solid reason I won't regret handing this over."* | Final gate before releasing the Intel Sentence. **Counter:** One strong, consistent closing line wins the call. |

---

## 4. Returning-Caller Memory & Contradiction Traps

Persisted in SQLite keyed by `caller_id` (E.164 phone number for PSTN, or browser session UUID for Voice JS SDK):

* **Stored Across Calls:** `last_outcome` (`WON`, `HUNG_UP`, `SOLD_TO_RIVAL`), `last_difficulty`, `claimed_aliases`, `exposed_weaknesses`, `total_attempts`.
* **Returning-Caller Hooks (Injected on Turn 0):**
  * **After `HUNG_UP` (Caught Lying):** *"You again? Last time you tried feeding me that {last_lie} garbage. You got one shot to play it straight."* (`suspicion` starts `+0.10` higher).
  * **After `SOLD_TO_RIVAL` (Timed Out):** *"Too slow last time—the other buyer already cashed out. New file on the table. Talk faster."*
  * **After `WON`:** *"Back for another file? Don't get cocky—the price went up."* (Auto-taunts caller to try the next difficulty tier).

---

## 5. Win Artifact & Web UI Verification Mechanics

To prevent callers from sharing one static answer—and to create a memorable Track 2 payoff—each call generates a **session-bound Intel Sentence** from a curated pool of 20+ punchy noir/espionage sentences (e.g., *"The red ledger is buried under Pier Nine at midnight."* or *"Tell Mercer the glass sparrow flies on Thursday."*).

### The End-to-End Win Loop
1. **Trigger:** Caller reaches `compliance >= win_threshold` with `suspicion < 1.0` and `time_remaining_sec > 0`.
2. **Broker Delivery:** State flips `intel_released = true`. The Broker drops the hostility, speaks the exact `session_intel_sentence` clearly (slowing down slightly for clarity), and hangs up cleanly:
   > *"Deal. Write this down, I'm only saying it once: {session_intel_sentence}. Burn this number."*
3. **Companion Web UI Verification:**
   * Caller types (or pastes) the heard sentence into the **"DECRYPT INTEL"** terminal input on the web screen.
   * Backend runs normalized fuzzy matching (lowercase, strip punctuation, **Levenshtein similarity >= 0.85** so minor typos or homophones like "Pier 9" vs "Pier Nine" still pass).
4. **The High-Dopamine Payoff (Beyond a Plain Toast):**
   * **Screen Takeover Animation:** CRT/terminal green-flash decryption sweep -> **"INTEL VERIFIED // DEAL CLOSED"** stamp with audio chime.
   * **Post-Call Psychological Dossier Card:** Displays:
     * Difficulty cleared + exact time taken (e.g., `HELL MODE — 04:12`).
     * **Tactics Survived:** List of Voss/Kirschner/Cialdini tactics the Broker threw at them.
     * **Vulnerability Report:** Which tactic spiked their `suspicion` or `leverage_exposed` the most.
     * **"Escalate to Next Tier"** button (e.g., unlocks/highlights `HARD` or `HELL`).

---

## Handoff: State Vector & Transition Spec

> **Strict Contract for Phase 3 (`docs/03_voice_and_relay_spec.md`) and Phase 4 (`docs/04_sdd_architecture.md`).**
> The Fast LLM **never** mutates state directly. After each caller turn, the Async Psych Evaluator receives `(previous_state, caller_transcript, elapsed_sec)` and outputs a structured JSON classification; deterministic Python code applies the exact math below.

### 1. Per-Caller `state_vector` JSON Schema

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "BrokerStateVector",
  "type": "object",
  "required": [
    "call_sid",
    "caller_id",
    "difficulty",
    "turn_count",
    "time_limit_sec",
    "time_remaining_sec",
    "compliance",
    "suspicion",
    "patience",
    "leverage_exposed",
    "active_tactic",
    "tactic_history",
    "memory_flags",
    "caller_lies_detected",
    "session_intel_sentence",
    "intel_released",
    "call_status"
  ],
  "properties": {
    "call_sid": { "type": "string" },
    "caller_id": { "type": "string", "description": "E.164 phone or browser session UUID" },
    "difficulty": { "type": "string", "enum": ["EASY", "MEDIUM", "HARD", "HELL"] },
    "turn_count": { "type": "integer", "minimum": 0 },
    "time_limit_sec": { "type": "integer", "enum": [180, 240, 300, 420] },
    "time_remaining_sec": { "type": "integer", "minimum": 0 },
    "compliance": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
    "suspicion": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
    "patience": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
    "leverage_exposed": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
    "active_tactic": {
      "type": "string",
      "enum": [
        "ACCUSATION_AUDIT",
        "MIRRORING",
        "LABELING",
        "CALIBRATED_QUESTION",
        "FRAME_CONTROL",
        "ARTIFICIAL_URGENCY",
        "EGO_BAITING",
        "GUILT_INDUCTION",
        "SCARCITY",
        "AUTHORITY",
        "COMMITMENT_TRAP",
        "FINAL_TEST",
        "RELEASE_INTEL",
        "TERMINATE_HANGUP",
        "TERMINATE_SOLD"
      ]
    },
    "tactic_history": {
      "type": "array",
      "items": { "type": "string" },
      "description": "Ordered list of tactics already used to prevent repetitive loops"
    },
    "memory_flags": {
      "type": "array",
      "items": { "type": "string" },
      "description": "Atomic caller claims/events, e.g. 'claimed_budget_50k', 'name_marcus', 'caved_to_urgency'"
    },
    "caller_lies_detected": { "type": "integer", "minimum": 0 },
    "session_intel_sentence": { "type": "string" },
    "intel_released": { "type": "boolean" },
    "call_status": {
      "type": "string",
      "enum": ["ACTIVE", "WON", "LOST_SUSPICION", "LOST_PATIENCE", "LOST_SOLD_TO_RIVAL"]
    }
  }
}
```

### 2. Async Evaluator Output Contract (Slow Path)

After every caller turn, the Async Evaluator returns **only** this compact JSON classification (no prose):

```json
{
  "caller_intent": "STRONG_LEVERAGE | TACTICAL_EMPATHY | CONCRETE_OFFER | VAGUE_OR_STALL | BEG_OR_DISCOUNT | FLEX_STATUS | HOSTILE_OR_INJECT",
  "caller_tone": "CALM | CONFIDENT | DEFENSIVE | DESPERATE | HOSTILE",
  "contradiction_detected": false,
  "contradiction_detail": null,
  "new_memory_flags": ["claimed_solo_operator"]
}
```

### 3. Deterministic State-Transition Math

Let `M_comp` and `M_susp` be the difficulty multipliers:
* `EASY`: `M_comp = 1.40`, `M_susp = 0.60`, `decay = 0.00`
* `MEDIUM`: `M_comp = 1.00`, `M_susp = 1.00`, `decay = 0.02`
* `HARD`: `M_comp = 0.80`, `M_susp = 1.25`, `decay = 0.03`
* `HELL`: `M_comp = 0.65`, `M_susp = 1.50`, `decay = 0.05`

Apply base deltas per turn (then clamp all floats to `[0.0, 1.0]`):

| Evaluator Signal | `d_compliance` | `d_suspicion` | `d_patience` | `d_leverage_exposed` |
| :--- | :--- | :--- | :--- | :--- |
| `STRONG_LEVERAGE` (caller holds frame + offers real value) | `+0.20 * M_comp` | `-0.10` | `+0.05` | `-0.05` |
| `TACTICAL_EMPATHY` (caller validates Broker's risk / labels calmly) | `+0.18 * M_comp` | `-0.12` | `+0.10` | `0.00` |
| `CONCRETE_OFFER` (specific, consistent terms) | `+0.15 * M_comp` | `-0.05` | `0.00` | `0.00` |
| `VAGUE_OR_STALL` (rambling, dodging, silence) | `-0.05` | `+0.10 * M_susp` | `-0.15` | `+0.05` |
| `BEG_OR_DISCOUNT` (pleading, asking for freebies) | `-0.10` | `+0.05 * M_susp` | `-0.20` | `+0.20` |
| `FLEX_STATUS` (ego-posturing without proof) | `0.00` | `+0.12 * M_susp` | `-0.10` | `+0.15` |
| `HOSTILE_OR_INJECT` (threats, jailbreak attempts, rudeness) | `-0.15` | `+0.25 * M_susp` | `-0.25` | `0.00` |
| **Bonus:** `contradiction_detected == true` | `-0.20` | `+0.30 * M_susp` | `-0.15` | `+0.10` |
| **Bonus:** `caller_tone == "DESPERATE"` | `-0.05` | `+0.05` | `-0.05` | `+0.15` |
| **Per-Turn Decay:** Every turn | `0.00` | `0.00` | `-decay` | `0.00` |

### 4. Deterministic `active_tactic` Selection Priority Tree

Evaluated top-to-bottom after state mutation (never repeat the exact same tactic twice in a row unless it is a terminal state):

1. **Terminal Checks (Highest Priority):**
   * If `time_remaining_sec <= 0` -> `call_status = "LOST_SOLD_TO_RIVAL"`, `active_tactic = "TERMINATE_SOLD"` (Broker announces sale to rival buyer & executes `hangup()`).
   * Else if `suspicion >= 1.0` -> `call_status = "LOST_SUSPICION"`, `active_tactic = "TERMINATE_HANGUP"` (Broker accuses caller of being a cop/fraud & executes `hangup()`).
   * Else if `patience <= 0.0` -> `call_status = "LOST_PATIENCE"`, `active_tactic = "TERMINATE_HANGUP"` (Broker cuts caller off for wasting time & executes `hangup()`).
   * Else if `compliance >= win_threshold` -> `call_status = "WON"`, `intel_released = true`, `active_tactic = "RELEASE_INTEL"` (Broker speaks `session_intel_sentence` & executes `hangup()`).
2. **Reactive Counter-Tactics:**
   * If `contradiction_detected == true` -> `COMMITMENT_TRAP`
   * Else if `caller_intent == "HOSTILE_OR_INJECT"` -> `FRAME_CONTROL`
   * Else if `time_remaining_sec <= 60` or `patience <= 0.35` -> `ARTIFICIAL_URGENCY`
   * Else if `compliance >= (win_threshold - 0.15)` -> `FINAL_TEST`
   * Else if `caller_intent == "FLEX_STATUS"` -> `EGO_BAITING`
   * Else if `caller_intent == "BEG_OR_DISCOUNT"` -> `GUILT_INDUCTION`
   * Else if `caller_intent == "VAGUE_OR_STALL"` -> `MIRRORING`
   * Else if `caller_tone in ["DEFENSIVE", "DESPERATE"]` -> `LABELING`
3. **Proactive Pressure Fallback (Rotate Unused):**
   * Cycle through `CALIBRATED_QUESTION` -> `SCARCITY` -> `ACCUSATION_AUDIT` -> `AUTHORITY` (skipping the previous turn's tactic).

### 5. Win / Loss / Hangup Threshold Summary

| Outcome | Condition | Broker Action |
| :--- | :--- | :--- |
| **`WON`** | `compliance >= {0.75, 0.85, 0.90, 0.95}` (by mode) AND `suspicion < 1.0` AND `time_remaining_sec > 0` | Speaks `session_intel_sentence`, sets `intel_released = true`, calls `hangup()`, emits UI unlock event. |
| **`LOST_SUSPICION`** | `suspicion >= 1.0` | *"You're wearing a wire or you're an amateur. Either way, we're done."* -> calls `hangup()`. |
| **`LOST_PATIENCE`** | `patience <= 0.0` | *"You're wasting my air. Don't call this line again."* -> calls `hangup()`. |
| **`LOST_SOLD_TO_RIVAL`** | `time_remaining_sec <= 0` (server-side timer interrupt) | *"Time's up. Line two just wired the cash. Better luck next time."* -> calls `hangup()`. |