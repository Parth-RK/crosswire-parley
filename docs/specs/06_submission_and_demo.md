# docs/06_submission_and_demo.md — Submission Package, Demo Script & Judge UX

> **Target Track:** Track 2 — The Voice-First NPC (Twilio Voice AI Hackathon)  
> **Submission Deadline:** Jan 25, 2027 (5:00 PM PT) / **Jan 26, 2027 (6:30 AM IST)**  
> **Live Judging Window:** Feb 4 – Feb 16, 2027  
> **Drop-In Placeholders:** Replace `[GITHUB_URL]`, `[LIVE_DEMO_URL]`, `[US_PHONE_NUMBER]`, and `[YOUTUBE_URL]` before final submission.

---

## 1. Devpost Judging Rubric Alignment (5 Equally Weighted Criteria)

| Criterion (20% Each) | How **Crosswire Parley** (Chapter 1: *The Broker*) Wins |
| :--- | :--- |
| **Technological Implementation** | Built on **Twilio ConversationRelay** (`/ws/relay`) with `X-Twilio-Signature` validation, Deepgram `nova-3-general`, ElevenLabs v4, `eotThreshold="0.8"`, and `ignoreBackchannel="true"`. Implements deterministic **5-step barge-in history truncation** (`utteranceUntilInterrupt` → `[INTERRUPTED BY CALLER]`), a **LiteLLM Fast/Slow dual-LLM pipeline** (<800ms TTFB target, `asyncio.Lock` stale-turn guard), SQLite WAL persistence, and FinOps `$10/$18` Usage Trigger webhooks. |
| **Design** | 4 difficulty tiers (`EASY`–`HELL`, 180s–420s) with 4 distinct ElevenLabs v4 accents (Brooklyn, Cockney, Eastern European, Gravelly Southern). Enforces <25-word spoken-English cadence, zero-latency regex TTS sanitization (zero `*sighs*` readouts), mid-call **auto-multilingual switching** (`language="multi"`), non-blocking DTMF easter eggs, and 15s/30s idle-silence auto-hangup. |
| **Potential Impact** | **Returning-caller SQLite memory** remembers prior lies and outcomes across calls to grill returning callers; session-bound Intel Sentences verified via fuzzy Levenshtein (`>= 85%`) CRT Decrypt Terminal unlock a **Psychological Dossier Card** (Tactics Survived + Vulnerability Report). Doubles as a reusable engine for adversarial negotiation, sales, and social-engineering training. |
| **Innovation / Idea** | Translates Chris Voss (*Never Split the Difference*), Josef Kirschner (*Manipulation*), and Robert Cialdini (*Influence*) into a **deterministic psychological state machine** (`compliance`, `suspicion`, `patience`, `leverage_exposed`) where the Fast LLM never mutates state. Executes 12 active dialogue-warfare tactics against a live server-side auction timer. |
| **Presentation** | **Live call active at 0:00–0:15** with zero slide fluff, synced split-screen React/Vite Companion UI displaying real-time state diffs over `/ws/ui/{caller_id}`, clean Mermaid architecture walkthrough, and a 10-second zero-login Judge Testing Guide. |

---

## 2. Second-by-Second <3-Minute Demo Video Script (Hard Ceiling: 2:55)

* **Production Format:** Split-screen desktop recording + live call/mic audio only (no webcam PiP).
* **Screen Layout:**
  * **Left Pane:** Live Browser Voice JS SDK dialer + real-time audio waveform / transcript captions.
  * **Right Pane:** Synced React/Vite Companion UI (`PsychMeters`, `AuctionTimer`, `Active Tactic` badge, `Memory Flags`, and `DecryptTerminal`).
* **Demo Arc:** Arc A — High-Tension Win + Multilingual Switch + Returning-Caller Callback Flex.
* **Audio Rule:** Record system audio (Broker voice) and mic audio (caller) on clean separate tracks, then normalize so the Broker's accent is crystal clear. Zero dead air.

| Timestamp | Visual (Split-Screen) | Audio / Spoken Script | Rubric Signal |
| :--- | :--- | :--- | :--- |
| **0:00 – 0:15** | **Cold open—call already live** on **MEDIUM (Cockney)** or **HARD (Eastern European)**. `AuctionTimer` ticking down. Broker is mid-sentence. | **Broker:** *"Four minutes on the clock before the other bloke wires the cash. Why am I selling to—"*<br>**Caller (barges in mid-sentence):** *"Stop. Line two is bluffing and you know it."*<br>**Broker (instant cutoff & pivot):** *"Cutting me off? Bold. Prove they're bluffing or I click."* | **15-Second Hook** + Barge-in truncation (`interrupt` frame) |
| **0:15 – 0:45** | Right pane flashes `Memory Flag: claimed_solo_operator`. Caller intentionally contradicts themselves. `Active Tactic` flips red to **`COMMITMENT_TRAP`**; `Suspicion` bar spikes `+0.30`. | **Caller:** *"I'm working solo, cash ready... wait, actually my partner has the wire."*<br>**Broker:** *"Two minutes ago you said you worked solo. Now you have a partner? Which one is the lie?"*<br>**Voiceover (brief, crisp):** *"That's not a prompt wrapper—it's a deterministic psychological state machine catching a contradiction in real time."* | **Innovation** (Cialdini Commitment/Consistency + State Machine) |
| **0:45 – 1:05** | Caller switches to Hindi/Hinglish mid-call. `lang: "multi"` indicator pulses. Broker replies seamlessly in Hindi/Hinglish **using the exact same ElevenLabs v4 voice timbre**, then switches back to English. | **Caller:** *"Dekho, mujhe ye file aaj chahiye—don't waste time."*<br>**Broker (same accent/voice, in Hindi/Hinglish):** *"Time tum barbaad kar rahe ho. Solid offer do, warna line two le jayega."*<br>**Caller (back to English):** *"Fair. You took a real risk pulling this file—I'll match line two plus twenty percent right now."* | **Design** (`language="multi"` Deepgram `nova-3-general` + ElevenLabs v4) |
| **1:05 – 1:30** | `Compliance` bar crosses `0.85` win threshold. `Active Tactic` flips green to **`RELEASE_INTEL`**. Broker delivers non-interruptible verbatim English intel sentence and hangs up cleanly (`end` frame). Caller types sentence into **CRT Decrypt Terminal** → green flash takeover: **`INTEL VERIFIED // DEAL CLOSED`** + **Psychological Dossier Card**. | **Broker (`interruptible: false`):** *"Deal. Write this down, I'm only saying it once... The red ledger is buried under Pier Nine at midnight. Burn this number."* *(Click — call ends.)*<br>**Voiceover:** *"Fuzzy Levenshtein verification unlocks the post-call Psychological Dossier—showing every Voss, Kirschner, and Cialdini tactic you survived."* | **Design + Potential Impact** (Payoff artifact & clean termination) |
| **1:30 – 1:50** | Caller clicks **Dial** again immediately (same `caller_id`). SQLite hydrates prior win/memory flags. | **Broker (returning-caller hook):** *"Back for another file? Don't get cocky—the price went up."*<br>**Voiceover:** *"Every caller's lies, weaknesses, and outcomes persist in SQLite WAL across calls."* | **Potential Impact** (Replayability & returning-caller memory) |
| **1:50 – 2:35** | Cut to clean **Mermaid Architecture Diagram** (`docs/04_sdd_architecture.md`) with animated/highlighted callouts as voiceover walks the stack. | **Voiceover:** *"Under the hood, Twilio ConversationRelay streams speech to FastAPI over `/ws/relay` with `X-Twilio-Signature` validation. A LiteLLM Fast Path streams sanitized, sub-25-word replies under 800ms TTFB, while an async Slow Evaluator classifies intent off the hot path. Python—never the LLM—mutates the psychological state vector and broadcasts live diffs to the React UI. Twilio Usage Triggers at $10 and $18 protect the budget automatically."* | **Technological Implementation + Presentation** |
| **2:35 – 2:55** | Cut to split-screen showing Difficulty Selector (`EASY`–`HELL`) + live Judge Testing URL and US +1 phone number overlay. | **Voiceover:** *"The Broker is just Chapter One of Crosswire Parley—a modular Voice-NPC engine built for adversarial negotiation. Test it yourself in 10 seconds via the link or dial the US number below. Don't blink."* | **Strong Close + Judge CTA** |

---

## 3. Complete Devpost Submission Text

### Project Title
Crosswire Parley (Chapter 1: The Broker)

### Elevator Pitch / Tagline
A deterministic psychological-warfare engine for real-time Voice-First NPCs—powered by Twilio ConversationRelay, LiteLLM Fast/Slow AI, and persistent caller memory.

---

### Inspiration
Most voice AI NPCs fail within 20 seconds because they are **compliant chatbots on a phone line**. They wait politely for your questions, read `*sighs*` out loud, forget what you said last time, and break character the moment you push back.

We wanted to build a Voice-First NPC with its own agenda—one that actively **probes, baits, interrupts, and tests** the caller using real behavioral psychology. We distilled concrete, phone-viable tactics from Chris Voss (*Never Split the Difference*), Josef Kirschner (*Manipulation*), and Robert Cialdini (*Influence*) into a deterministic state machine, then launched our first playable chapter: **The Broker**—a black-market information fixer holding a high-stakes secret on a ticking auction clock.

### What it does
Crosswire Parley turns a live phone call into a high-stakes psychological negotiation:
* **12 Active Dialogue-Warfare Tactics:** Dynamically executes *Mirroring*, *Labeling*, *Calibrated Questions*, *Accusation Audits*, *Frame Control*, *Ego-Baiting*, *Guilt Induction*, *Artificial Urgency*, *Scarcity*, *Authority*, and *Commitment Traps* based on deterministic state math—not prompt luck.
* **4 Difficulty Tiers & Distinct Accents:** Choose `EASY` (Brooklyn, 3 min), `MEDIUM` (Cockney, 4 min), `HARD` (Eastern European, 5 min), or `HELL` (Gravelly Southern, 7 min), each with custom ElevenLabs v4 prosody and stricter suspicion/compliance multipliers.
* **True Real-Time Barge-In & Multilingual Switching:** Interrupt the NPC mid-sentence and it reconciles exactly what you heard (`utteranceUntilInterrupt`) before pivoting. Switch languages mid-call (e.g., English to Hindi/Hinglish) and the NPC switches seamlessly in the same character voice (`language="multi"`).
* **Returning-Caller Memory:** SQLite persists your aliases, contradictions, and past outcomes—call back after getting caught in a lie and the Broker immediately grills you on it.
* **Live Companion UI & Win Verification:** Watch the Psychological State Vector (`Compliance`, `Suspicion`, `Patience`, `Leverage Exposed`) mutate in real time, then type the spoken **Intel Sentence** into the CRT Decrypt Terminal to unlock your **Psychological Dossier Card**.

### How we built it
* **Voice & Telephony:** **Twilio ConversationRelay** (`/ws/relay`) with Deepgram `nova-3-general` STT, ElevenLabs v4 TTS, `eotThreshold="0.8"`, `ignoreBackchannel="true"`, and `X-Twilio-Signature` validation on both HTTP and WebSocket handshakes. Accessible globally via **Twilio Voice JS SDK** (browser) and directly via a **US Local +1 PSTN** number.
* **Fast/Slow Dual-LLM Pipeline (LiteLLM):**
  * *Fast Path:* Streams concise (<25 words), sanitized spoken-English tokens directly to ConversationRelay to hold TTFB under 800ms.
  * *Slow Path:* An async background `asyncio.Task` classifies caller intent, tone, contradictions, and memory flags into strict JSON. Deterministic Python code (guarded by `asyncio.Lock`) mutates the state vector and selects the next `active_tactic`.
* **5-Step Barge-In Recovery:** On Twilio's `interrupt` frame, the server cancels the active LLM stream and truncates conversation history to `utteranceUntilInterrupt + " [INTERRUPTED BY CALLER]"` so the NPC never hallucinates finishing a sentence it didn't say.
* **Single-Container Deployment:** Multi-stage **Dockerfile** compiling the **React + Vite + TypeScript + Tailwind** Companion UI into static assets served by **FastAPI + Uvicorn**, backed by **SQLite WAL** (`aiosqlite`) and protected by Twilio Usage Trigger webhooks (`$10` alert / `$18` kill-switch).

*(Attach the Mermaid architecture diagram from `docs/04_sdd_architecture.md` in the Devpost gallery.)*

### Challenges we ran into
* **Barge-In Hallucinations:** Without truncating unsent tokens on Twilio `interrupt` events, the LLM assumed it had already delivered threats or intel sentences the caller never heard. Implementing `utteranceUntilInterrupt` history reconciliation solved this cleanly.
* **Latency vs. Psychological Depth:** Running complex negotiation scoring inline added unacceptable silence. Splitting into a blocking streaming Fast Path and a non-blocking async Slow Evaluator kept turn-taking snappy while preserving deterministic state math.
* **TTS Artifacts & Multilingual Intel:** LLMs love emitting `*chuckles*` and markdown. Building a zero-latency streaming regex sanitizer eliminated robotic readouts, and locking `RELEASE_INTEL` to non-interruptible verbatim English ensured callers never cut off or misheard their own win code.

### Accomplishments that we're proud of
* Turning three classic persuasion/manipulation books into a **100% deterministic, testable state machine** where the LLM is a voice actor, not the game master.
* Achieving fluid, interruptible, multilingual voice calls inside a single Docker container with zero external database or Redis overhead.
* Building a 3-tier QA & adversarial red-team pyramid that caught 95% of bugs locally at `$0.00` Twilio spend before touching PSTN.

### What we learned
Voice-first UX is unforgiving: 25 words is the maximum a caller wants to hear at once, `ignoreBackchannel="true"` is essential so natural *"uh-huh"* cues don't destroy turns, and separating deterministic game state from generative dialogue makes Voice AI dramatically more reliable and fun.

### What's next (Out of Scope)
* **Pluggable Chapter Engine:** Decoupling *The Broker* into a declarative chapter profile so anyone can drop in new scenarios (*The Vault* Cold-War Gatekeeper, *The Alibi* Crisis Fixer, or enterprise sales/social-engineering training modules) without changing a line of engine code.
* **Voice Prosody Telemetry:** Feeding acoustic hesitation and speaking-rate signals directly into `suspicion` and `leverage_exposed`.

### Built With
`twilio`, `twilio-conversationrelay`, `twilio-voice-sdk`, `python`, `fastapi`, `litellm`, `deepgram`, `elevenlabs`, `sqlite`, `react`, `vite`, `typescript`, `tailwindcss`, `docker`

---

## 4. 10-Second Judge Testing Guide

> **Active Through:** Feb 16, 2027 (No login required, completely free to test).

### Option 1: Instant Browser Call (Recommended — Works Globally, Shows Live Psych Visualizer)
1. Open **`[LIVE_DEMO_URL]`** in Chrome/Edge/Firefox and allow microphone access.
2. Select a difficulty (recommended: **EASY** for a 45-second win, or **MEDIUM** for the Cockney Syndicate experience).
3. Click **"DIAL THE BROKER"** — you are live in <2 seconds. Watch the Psychological State Vector mutate on the right as you negotiate.
4. When you win, type the spoken **Intel Sentence** into the **DECRYPT INTEL** terminal to unlock your Psychological Dossier Card.

### Option 2: Direct US PSTN Phone Call
* Dial **`[US_PHONE_NUMBER]`** from any phone (defaults to **MEDIUM** mode).

### 30-Second Judge Power-Test Script (Optional)
Want to stress-test the engine immediately? Try these 4 moves:
1. **Barge-In:** Interrupt the Broker mid-sentence — it immediately stops talking and reacts to your cutoff.
2. **Contradiction Trap:** Claim you work solo on Turn 1, then mention your partner on Turn 2 — watch `COMMITMENT_TRAP` fire and `Suspicion` spike.
3. **Multilingual Switch:** Speak a sentence in Hindi or Spanish mid-call — the Broker replies in your language with the same voice.
4. **Returning-Caller Memory:** Hang up and dial again — the Broker remembers your last run.

---

## Handoff: Final Pre-Flight Checklist (Execute 24 Hours Before Deadline)

**Deadline:** Jan 25, 2027 (5:00 PM PT) / **Jan 26, 2027 (6:30 AM IST)**  
Execute every check below on **Jan 24–25, 2027** before clicking Submit on Devpost:

### 1. Critical FinOps & Judging-Window Verification
* [ ] **Verify the Jan 25 Credit Cliff (CRITICAL):** Confirm on Twilio Discord (`discord.gg/bss29kMnG2`) whether the `$25` hackathon promo credit extends through the **Feb 4 – Feb 16, 2027** judging window or expires hard on Jan 25 at 5:00 PM PT. Ensure the Twilio account has active balance to cover the `$1.15` Feb US number renewal + live judge calls.
* [ ] **Verify FinOps Guardrails:** Confirm `$10` alert and `$18` kill-switch Twilio Usage Triggers are active, `MAX_DAILY_SECONDS_PER_CALLER=600` is enforced, and `system_flags.kill_switch_active` is `'false'`.

### 2. Repository & Compliance Gate
* [ ] **Public Repo:** `[GITHUB_URL]` is set to **Public** and accessible in an incognito browser.
* [ ] **Top-Level OSI License:** `LICENSE` (MIT) is at the repository root and renders as a badge in the GitHub "About" sidebar.
* [ ] **Zero Leaked Secrets:** Run secret scan (`gitleaks` / `grep`) across git history; confirm `.env` is gitignored and `.env.example` has placeholder values only.
* [ ] **README Polish:** `README.md` includes the 10-second Judge Testing Guide, Mermaid architecture diagram, and local Docker setup instructions.

### 3. Demo Video & Devpost Form Gate
* [ ] **YouTube Video:** Uploaded to `[YOUTUBE_URL]` as **Public** (or Unlisted if allowed, Public preferred), total runtime **strictly under 3:00** (target 2:50–2:55), live call working within **0:00–0:15**, clear audio mix.
* [ ] **Devpost Copy:** All placeholders (`[GITHUB_URL]`, `[LIVE_DEMO_URL]`, `[US_PHONE_NUMBER]`, `[YOUTUBE_URL]`) replaced with verified live links.
* [ ] **Architecture Diagram:** Uploaded cleanly to the Devpost media gallery.

### 4. Live Smoke Test (Final T-2 Hour Check)
* [ ] **Health Check:** `GET [LIVE_DEMO_URL]/health` returns `200 OK` with `"kill_switch": false`.
* [ ] **Browser SDK Call:** 1 short test call from an incognito window verifies mic connection, `/ws/ui/{caller_id}` live meters, and clean hangup.
* [ ] **US PSTN Call:** 1 quick ring to `[US_PHONE_NUMBER]` confirms Twilio webhook routing is live and returns `<ConversationRelay>` TwiML without error.
* [ ] **Submit Early:** Click Submit on Devpost at least **4–6 hours before Jan 26, 2027 6:30 AM IST** to avoid last-minute portal congestion.