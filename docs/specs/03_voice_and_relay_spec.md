# `docs/03_voice_and_relay_spec.md` — Voice Craft, Latency & ConversationRelay Spec

## 1. Voice UX, Multi-Accent Roster & Multilingual Architecture

### 1.1 Provider Lock (Cost & Multilingual Constraint)
Twilio ConversationRelay's automatic language detection (`language="multi"`) **only works when paired with `transcriptionProvider="Deepgram"` and `ttsProvider="ElevenLabs"`**—any other provider combination throws a session error. Both are bundled inside ConversationRelay's flat `$0.0700/min` rate, preserving the `$25.00` zero-recharge budget defined in `docs/01_twilio_economics.md`.

* **Disabled Add-Ons (FinOps Guardrail):** Call Recording, Answering Machine Detection (AMD), Voice Insights Advanced, and Twilio Conversation Memory remain strictly disabled.
* **ElevenLabs v4 Formatting Rule:** ElevenLabs `v3`/`v4` models do **not** support SSML tags (sending `<break>` or `<prosody>` causes literal readout or errors). Pacing and tension are controlled exclusively through punctuation (`...`, `—`), short sentence cadence (under 25 words per turn), and the `VOICE_ID-MODEL-SPEED_STABILITY_SIMILARITY` string.

### 1.2 Difficulty-Mapped ElevenLabs Character Voices
Each difficulty tier from `docs/02_psych_mechanics.md` loads a distinct ElevenLabs voice ID and prosody profile dynamically at TwiML generation time (`POST /twiml?difficulty=...`). Voice IDs below use ElevenLabs's `VOICE_ID-MODEL-SPEED_STABILITY_SIMILARITY` format (swap placeholder IDs with your chosen ElevenLabs library IDs from the Twilio Console Voice list in `.env`):

| Difficulty | Persona & Accent | Env Variable | ElevenLabs Format (`MODEL-SPD_STAB_SIM`) | Prosody Profile |
| :--- | :--- | :--- | :--- | :--- |
| **EASY** | Street-Smart Brooklyn Fixer | `VOICE_ID_EASY` | `{ID}-v4-1.02_0.55_0.75` | Relaxed, conversational cadence; medium stability for natural slang. |
| **MEDIUM** | Sharp Cockney / East London Syndicate | `VOICE_ID_MEDIUM` | `{ID}-v4-1.08_0.45_0.80` | Faster tempo (`1.08`), lower stability (`0.45`) for punchy, cynical inflection. |
| **HARD** | Cold Eastern European / Clinical Fixer | `VOICE_ID_HARD` | `{ID}-v4-0.95_0.75_0.85` | Deliberate, slower tempo (`0.95`), high stability (`0.75`) for icy precision. |
| **HELL** | Gravelly Southern / Unhinged Auctioneer | `VOICE_ID_HELL` | `{ID}-v4-1.12_0.35_0.80` | Predatory, fast (`1.12`), low stability (`0.35`) for theatrical menace. |

### 1.3 Mid-Call Multilingual Switching (`language="multi"`)
* **Inbound STT:** Setting `language="multi"` with `transcriptionProvider="Deepgram"` and `speechModel="nova-3-general"` automatically transcribes English, Hindi, Spanish, French, and mixed code-switching (e.g., Hinglish) without dropping the call.
* **Outbound TTS:** Every outbound `text` token stream sets `"lang": "multi"` on the **first token** of the reply. ElevenLabs detects the response language from the streamed text and renders it in the same character voice, keeping the Broker's timbre intact even if the caller switches to Hindi mid-interrogation.
* **Prompt Rule:** The Fast LLM system prompt instructs: *"Reply in the exact language the caller just spoke, keeping your underworld fixer persona and staying under 25 words. Exception: when delivering `session_intel_sentence` on `RELEASE_INTEL`, always speak the exact English intel sentence verbatim so the caller can enter it into the decryption terminal."*

### 1.4 Non-Blocking DTMF Easter Eggs (`dtmfDetection="true"`)
Because outbound/inbound DTMF over Indian PSTN is *Not Guaranteed* (per `docs/01_twilio_economics.md`), keypad inputs are **never required to win**. On Browser Voice JS SDK and US PSTN calls, pressing a key triggers an in-character Broker reaction without mutating `compliance` unfairly:

| Key | Broker Reaction (Injected as Synthetic Event) |
| :--- | :--- |
| `0`–`9` | *"Stop mashing buttons on a burn line, amateur. Talk."* (`patience -= 0.03`) |
| `*` | Broker snaps the exact remaining auction time: *"You've got {time_remaining_sec} seconds left. Move."* |
| `#` | Broker taunts with rival buyer status: *"Line two's still holding. You gonna beat their offer or waste my air?"* |

---

## 2. End-to-End Latency Budget (Target: < 800ms TTFB)

Time-to-First-Byte (TTFB) is measured from the moment the caller stops speaking to the first audible phoneme leaving Twilio's media edge.

| Pipeline Stage | Budget (ms) | Optimization Strategy |
| :--- | :---: | :--- |
| **1. PSTN / WebRTC Media Ingress + Deepgram STT** | `160 ms` | `speechModel="nova-3-general"` with streaming acoustic frames. |
| **2. Semantic End-of-Turn (EOT) Detection** | `180 ms` | `turnDetection="true"`, `eotThreshold="0.8"`, `turnMinSilence="300"` (fires early when semantic completion confidence crosses `0.8`). |
| **3. Twilio → FastAPI WebSocket Network Hop** | `35 ms` | Host FastAPI in US-East (`us-east-1` / Virginia) close to Twilio's primary media POPs. |
| **4. Fast LLM Time-to-First-Token (TTFT)** | `240 ms` | Model-agnostic streaming client (e.g., `gemini-2.5-flash` / `gpt-4.1-mini`), compact system prompt (< 600 tokens), `max_tokens=60`. **Async Psych Evaluator runs strictly off the hot path** (updates `state_vector` for turn `N+1`). |
| **5. Zero-Latency Sanitizer & Clause Flusher** | `10 ms` | Streaming regex buffer flushes immediately on token boundaries (never waits for full sentence). |
| **6. ElevenLabs TTS First-Audio-Byte + Egress** | `145 ms` | ElevenLabs `v4` streaming synthesis via ConversationRelay's persistent internal connection. |
| **TOTAL TARGET TTFB** | **`770 ms`** | **30ms safety margin under the 800ms ceiling.** |

### Speculative Warmup (Optional Latency Shaver)
Enable `partialPrompts="true"` and `includeInPrompt="turn-state"` in TwiML. While `turnState` is `"start"` or `"interim"`, the server keeps the HTTP/2 connection to the LLM provider warm and pre-fetches the caller's latest `state_vector` from memory, but **only triggers LLM generation when `last === true` (`turnState === "end"`)** to avoid burning duplicate LLM tokens.

---

## 3. Barge-In Recovery & History Truncation Algorithm

When a caller interrupts the Broker mid-sentence, Twilio immediately halts audio playback and sends an `interrupt` frame containing `utteranceUntilInterrupt` (the exact substring the caller actually heard). If you leave the full unsent LLM reply in conversation history, the Broker will hallucinate that it already delivered a threat or intel sentence it never finished.

### Deterministic 5-Step Recovery Loop
Maintain a per-call `TurnContext` object in memory:
* `active_llm_task: asyncio.Task | None`
* `streamed_buffer: str` (accumulates every sanitized token sent to Twilio for the current turn)
* `assistant_msg_index: int` (index of the in-progress assistant message in `conversation_history`)

When an `interrupt` event arrives:
1. **Abort Generation:** Immediately call `active_llm_task.cancel()` and set an `asyncio.Event` (`abort_stream`) so zero additional `text` tokens are written to the WebSocket.
2. **Reconcile Spoken Text:** Read `spoken = event["utteranceUntilInterrupt"].strip()`.
   * If `spoken` is non-empty: replace `conversation_history[assistant_msg_index]["content"]` with `f"{spoken} [INTERRUPTED BY CALLER]"`.
   * If `spoken` is empty (caller barged in before the first phoneme played): pop the assistant message from `conversation_history` entirely.
3. **Protect Terminal Win State:** On `RELEASE_INTEL`, `TERMINATE_HANGUP`, and `TERMINATE_SOLD`, all outbound `text` tokens are sent with `"interruptible": false`. Twilio will ignore caller speech during the final line so the caller cannot accidentally cut off their own `session_intel_sentence`.
4. **Psychological Penalty Hook:** Increment `interrupt_count` in the session telemetry. If the caller interrupts the Broker more than twice in 30 seconds, pass `interrupted_broker=True` to the Async Psych Evaluator (triggers `FRAME_CONTROL` on the next turn).
5. **Await Next `prompt`:** Do not send a filler reply on `interrupt`—wait for Twilio's subsequent `prompt` frame (`last: true`) containing what the caller interrupted *with*.

---

## 4. Server-Side Auction Timer & Preemption Logic

The auction countdown (`180s` / `240s` / `300s` / `420s`) runs as an `asyncio` background task started on the `setup` event:
* **60-Second Warning Flag:** When `time_remaining_sec <= 60`, sets a flag so the next turn deterministically selects `ARTIFICIAL_URGENCY`.
* **Hard Expiration (`time_remaining_sec <= 0`):**
  1. Cancels any active LLM stream (`abort_stream.set()`).
  2. Mutates `state_vector.call_status = "LOST_SOLD_TO_RIVAL"` and `active_tactic = "TERMINATE_SOLD"`.
  3. Sends a single preemptive, uninterruptible `text` frame (`"preemptible": false`, `"interruptible": false`, `"last": true`):
     `"Time's up. Line two just wired the cash. Better luck next time."`
  4. Immediately follows with `{"type": "end", "handoffData": "{\"outcome\":\"LOST_SOLD_TO_RIVAL\"}"}` so Twilio hangs up cleanly right after the final word finishes playing.

---

## 5. TTS Output Sanitization & Prosody Rules

Every chunk yielded by the Fast LLM passes through a streaming sanitizer before serialization into a `text` frame:

1. **Block Stage Directions & Brackets:** Buffer tokens if `*`, `[`, or `(` is opened until the matching closing delimiter arrives, then drop the entire span (prevents `*sighs*`, `[laughs]`, `(pauses)` from ever reaching TTS).
2. **Strip Markdown & Code Artifacts:** Remove `**`, `__`, `` ` ``, `#`, `~`, bullet prefixes (`- `, `1. `), and raw URLs.
3. **Spoken-English Normalization:**
   * Currency shorthand: `$50k` → `50 grand`, `$100` → `100 dollars`
   * Symbols: `&` → `and`, `%` → `percent`, `/` → `or`
   * Emojis / non-speech Unicode: stripped completely.
4. **Hard 25-Word Guardrail:** Track word count per turn (except on `RELEASE_INTEL`). If the LLM exceeds 28 words without hitting a period/question mark, force-close the stream at the next clause boundary (`.`, `?`, `!`, `—`) and emit `"last": true`.

---

## Handoff: Voice Interface Contract

**Strict Contract for Phase 4 (`docs/04_sdd_architecture.md`) and Phase 5 (`docs/05_test_and_hardening.md`).**

### 1. Exact TwiML Template (`POST /twiml`)
Returned dynamically by FastAPI when a US PSTN caller or Browser Voice JS SDK client connects. Validate `X-Twilio-Signature` on both `/twiml` and `/ws/relay`.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Connect action="https://{HOST}/twilio/call-status">
    <ConversationRelay
      url="wss://{HOST}/ws/relay"
      ttsProvider="ElevenLabs"
      voice="{DIFFICULTY_VOICE_STRING}"
      transcriptionProvider="Deepgram"
      speechModel="nova-3-general"
      language="multi"
      turnDetection="true"
      eotThreshold="0.8"
      turnMinSilence="300"
      partialPrompts="true"
      includeInPrompt="turn-state"
      interruptible="speech"
      welcomeGreeting="{DIFFICULTY_OPENING_LINE}"
      welcomeGreetingInterruptible="speech"
      ignoreBackchannel="true"
      interruptSensitivity="medium"
      dtmfDetection="true"
      hints="Broker, Zurich, ledger, Pier Nine, wire, clearance, line two"
    >
      <Parameter name="difficulty" value="{DIFFICULTY}" />
      <Parameter name="caller_id" value="{CALLER_ID}" />
      <Parameter name="client_type" value="{CLIENT_TYPE}" />
    </ConversationRelay>
  </Connect>
</Response>
```

*Note: `{CLIENT_TYPE}` is `"browser_sdk"` or `"us_pstn"`. `{DIFFICULTY}` defaults to `"MEDIUM"` for direct US PSTN dial-ins without a web session.*

### 2. WebSocket JSON Payload Contract (`wss://{HOST}/ws/relay`)

#### Inbound Frames (Twilio → FastAPI Server)

**`setup`** (session bootstrap):
```json
{
  "type": "setup",
  "sessionId": "VXxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
  "callSid": "CAxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
  "parentCallSid": "",
  "from": "+14155550199",
  "to": "+14155550100",
  "direction": "inbound",
  "customParameters": {
    "difficulty": "HELL",
    "caller_id": "+14155550199",
    "client_type": "us_pstn"
  }
}
```

**`prompt`** (caller speech; process LLM only when `last == true`):
```json
{
  "type": "prompt",
  "voicePrompt": "Look, I know line two is bluffing. I can wire fifty grand right now.",
  "lang": "en-US",
  "last": true,
  "turnState": "end"
}
```

**`interrupt`** (caller barge-in; triggers history truncation):
```json
{
  "type": "interrupt",
  "utteranceUntilInterrupt": "You probably think I'm bluffing about the",
  "durationUntilInterruptMs": 1420
}
```

**`dtmf`** (optional easter egg):
```json
{
  "type": "dtmf",
  "digit": "*"
}
```

**`error`** (protocol/provider error; log and fail gracefully):
```json
{
  "type": "error",
  "code": "64107",
  "description": "Invalid JSON message format"
}
```

#### Outbound Frames (FastAPI Server → Twilio)

**`text` — Standard Streamed Token (First Chunk with `lang: "multi"`):**
```json
{
  "type": "text",
  "token": "Fifty grand? ",
  "last": false,
  "lang": "multi",
  "interruptible": true,
  "preemptible": true
}
```

**`text` — Final Chunk of Standard Turn:**
```json
{
  "type": "text",
  "token": "Prove it.",
  "last": true,
  "interruptible": true,
  "preemptible": true
}
```

**`text` — Terminal Win Delivery (`RELEASE_INTEL`, Non-Interruptible):**
```json
{
  "type": "text",
  "token": "Deal. Write this down, I'm only saying it once... The red ledger is buried under Pier Nine at midnight. Burn this number.",
  "last": true,
  "lang": "en-US",
  "interruptible": false,
  "preemptible": false
}
```

**`end` — Clean Session Termination (Sent Immediately After Terminal `text` Frame):**
```json
{
  "type": "end",
  "handoffData": "{\"call_status\":\"WON\",\"difficulty\":\"HELL\",\"intel_released\":true}"
}
```

### 3. TTS Output Sanitization Regex Pipeline (Python)
Apply in exact order inside the streaming sanitizer before emitting any `text` frame:

```python
import re

TTS_SANITIZATION_RULES: list[tuple[re.Pattern, str]] = [
    # 1. Strip stage directions: *sighs*, [laughs], (pauses)
    (re.compile(r"\*[^*]{1,40}\*"), ""),
    (re.compile(r"\[[^\]]{1,40}\]"), ""),
    (re.compile(r"\([^)]{1,40}\)"), ""),

    # 2. Strip markdown formatting, headings, code fences, and list prefixes
    (re.compile(r"```[\s\S]*?```"), ""),
    (re.compile(r"[*_`~#>]"), ""),
    (re.compile(r"(?m)^\s*(?:[-•]|\d+\.)\s+"), ""),

    # 3. Strip URLs and emojis / non-speech pictographs
    (re.compile(r"https?://\S+"), ""),
    (re.compile(r"[\U00010000-\U0001FFFF]"), ""),

    # 4. Normalize spoken symbols & currency shorthand
    (re.compile(r"\$(\d+)\s*[kK]\b"), r"\1 grand"),
    (re.compile(r"\$(\d+(?:,\d{3})*)"), r"\1 dollars"),
    (re.compile(r"\s*&\s*"), " and "),
    (re.compile(r"(\d+)\s*%"), r"\1 percent"),

    # 5. Collapse excessive whitespace while preserving natural pauses (... and —)
    (re.compile(r"\.{4,}"), "..."),
    (re.compile(r"[ \t]{2,}"), " "),
]

def sanitize_tts_text(raw: str) -> str:
    text = raw
    for pattern, repl in TTS_SANITIZATION_RULES:
        text = pattern.sub(repl, text)
    return text.strip()
```

### 4. WebSocket Error-Handling Contract
* **`64101` (Invalid `interruptible`/`preemptible`):** Strictly type-check outbound payloads with Pydantic before `ws.send_json()`.
* **`64106` (Unconfigured Language):** Always fall back to `"lang": "multi"` (never emit undeclared ISO codes).
* **`64107` (Malformed JSON — 10 consecutive kills call):** Wrap every `send_json` in a schema validator and drop empty-string tokens (`token == ""` when `last == false`).
* **WebSocket Disconnect / Timeout:** On `WebSocketDisconnect`, immediately cancel `active_llm_task` and `auction_timer_task`, and flush the final `state_vector` + `memory_flags` to SQLite so returning-caller memory is never lost.