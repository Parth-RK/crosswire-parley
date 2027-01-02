# `docs/specs/03_voice_and_relay_spec.md`: Voice, Latency & ConversationRelay Contract

This spec defines the voice provider pairing, latency strategy, barge-in recovery, timer preemption, TTS sanitization pipeline, TwiML template, and WebSocket JSON contract for Twilio ConversationRelay.

## 1. Provider Pairing & Voices

- Automatic multilingual detection (`language="multi"`) requires `transcriptionProvider="Deepgram"` (`speechModel="nova-3-general"`) and `ttsProvider="ElevenLabs"`. Do not mix other providers while `language="multi"` is enabled.
- Disable Call Recording, AMD, Voice Insights Advanced, and Twilio Conversation Memory.
- Do not emit SSML tags (`<break>`, `<prosody>`). ElevenLabs v4 reads them literally; control pacing with punctuation and short sentences.
- Map optional per-difficulty voice overrides through `VOICE_ID_EASY`, `VOICE_ID_MEDIUM`, `VOICE_ID_HARD`, and `VOICE_ID_HELL` using `VOICE_ID-v4-SPEED_STABILITY_SIMILARITY`. When blank (or prefixed `xxxxxxxx-`), omit the `voice` attribute so Twilio selects its default ElevenLabs voice for `language="multi"`.
- On every reply's first chunk, send `"lang": "multi"` so TTS matches the caller's language mid-call. On `RELEASE_INTEL`, speak `<lead_sentence>` verbatim in English (`"lang": "en-US"`) so decryption matching works reliably.

### Optional DTMF Handling (`dtmfDetection="true"`)

DTMF must never be required to negotiate or win:
- Single digits `0`–`9` (when idle): in-character rebuke, `-0.03` patience.
- `*`: speak exact remaining seconds.
- `#` (when idle): rival taunt.
- `#PIN#` (while `settlement_status == "ESCROW_STAGED"`): buffer digits (single-frame or digit-by-digit) to verify the 4-digit release PIN without draining patience.

## 2. Latency Budget & Bounded Perceive-then-Speak

Target under `800ms` TTFB from caller end-of-turn to first audible phoneme:

| Stage | Budget (ms) | Strategy |
| :--- | :---: | :--- |
| Media ingress + Deepgram STT | `160` | `speechModel="nova-3-general"` streaming frames |
| End-of-turn (EOT) detection | `180` | `turnDetection="true"`, `eotThreshold="0.8"`, `turnMinSilence="300"` |
| Twilio -> backend WS hop | `35` | Deploy backend near Twilio media POPs (for example, US-East) |
| Fast LLM TTFT | `240` | Compact `<650`-token prompt, `FAST_MAX_TOKENS=100`, `DISABLE_THINKING=true` |
| Streaming sanitizer | `10` | Flush on token boundaries with bracket holdback |
| ElevenLabs TTS first byte | `145` | Persistent ConversationRelay synthesis stream |
| Total target | `770` | Logs warning when TTFB exceeds `LATENCY_WARN_TTFB_MS` (`1200ms`) |

Bounded wait contract:
- Launch the slow evaluator (`EVAL_MODEL`, JSON mode, `EVAL_MAX_TOKENS=350`, `temperature=0.0`) at turn start.
- Wait up to `EVAL_WAIT_MS` (`550ms` default, raised to `1200ms` when single-turn bounds could cross a terminal state) before starting fast speech.
- If evaluation misses the deadline, stream with prior state and merge the evaluation result asynchronously under `state_lock`.
- Enable `partialPrompts="true"` and `includeInPrompt="turn-state"` to keep connections warm, but generate LLM replies only when `last === true`.

## 3. Barge-In Recovery (5 Steps)

Maintain a per-call `TurnContext` (`active_llm_task`, `streamed_buffer`, `assistant_msg_index`, `abort_stream`). When `interrupt` arrives:
1. Set `abort_stream` and cancel `active_llm_task` so no further tokens are written.
2. Read `spoken = event["utteranceUntilInterrupt"].strip()`. If non-empty, replace the assistant history entry with `f"{spoken} [INTERRUPTED BY CALLER]"`; if empty, remove the entry.
3. Keep terminal frames (`RELEASE_INTEL`, `TERMINATE_HANGUP`, `TERMINATE_SOLD`) uninterruptible (`"interruptible": false`, `"preemptible": false`) so callers cannot cut off their own lead.
4. Record the interrupt timestamp; more than 2 interrupts in 30 seconds sets `interrupted_broker=True` for end-of-call scoring.
5. Do not send filler on `interrupt`; wait for the next `prompt` with `last: true`.

## 4. Auction Timer & Idle Silence Preemption

- Run `AuctionTimer` on a 1s loop started on `setup`. Flag urgent pacing inside `60s`. Broadcast UI updates every `5s` (every `1s` inside the final `60s`).
- On `time_remaining_sec <= 0`, cancel active generation, set `LOST_SOLD_TO_RIVAL` / `TERMINATE_SOLD`, send one uninterruptible terminal `text` frame, and send `{"type": "end", ...}`.
- Run `IdleSilenceWatcher` reset on every `prompt`: warn at `IDLE_SILENCE_WARN_SEC` (`15s`), hang up (`LOST_PATIENCE`) at `IDLE_SILENCE_HANGUP_SEC` (`30s`).

## 5. TTS Sanitization Rules

Apply in order before emitting any `text` frame:
1. Hold and drop bracketed stage directions: `*...*`, `[...]`, `(...)`.
2. Strip markdown, code fences, list prefixes, URLs, and emojis.
3. Normalize spoken forms: `$50k` -> `50 grand`, `$100` -> `100 dollars`, `&` -> `and`, `%` -> `percent`, `/` -> `or`.
4. Collapse repeated whitespace/dots while preserving natural pauses (`...`).
5. On non-terminal turns, enforce the 28-word hard ceiling (closing at the next clause boundary inside a 6-word grace). Disable the word cap on `RELEASE_INTEL`.
6. Check output against contraction-expanded `chapter.persona.banned_phrases` for telemetry/guarding.

## 6. TwiML & WebSocket Contract

### TwiML Template (`POST /twiml`, `POST /voice`)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Connect action="https://{PUBLIC_HOST}/twilio/call-status">
    <ConversationRelay
      url="wss://{PUBLIC_HOST}/ws/relay"
      ttsProvider="ElevenLabs"
      transcriptionProvider="Deepgram"
      speechModel="nova-3-general"
      language="multi"
      turnDetection="true"
      eotThreshold="0.8"
      turnMinSilence="300"
      partialPrompts="true"
      includeInPrompt="turn-state"
      interruptible="speech"
      welcomeGreeting="{GREETING}"
      welcomeGreetingInterruptible="speech"
      ignoreBackchannel="true"
      interruptSensitivity="medium"
      dtmfDetection="true"
      hints="{CHAPTER_STT_HINTS}"
    >
      <Parameter name="chapter_id" value="{CHAPTER_ID}" />
      <Parameter name="story_id" value="{STORY_ID}" />
      <Parameter name="difficulty" value="{DIFFICULTY}" />
      <Parameter name="caller_id" value="{CALLER_ID}" />
      <Parameter name="client_type" value="{CLIENT_TYPE}" />
    </ConversationRelay>
  </Connect>
</Response>
```

Include `voice="{VOICE_ID}"` only when configured and not blank or `xxxxxxxx-`-prefixed. Omit `story_id` when unset.

### Key WebSocket Frames (`WS /ws/relay`)

- Inbound: `setup` (`callSid`, `from`, `customParameters`), `prompt` (`voicePrompt`, `lang`, `last`, `turnState`), `interrupt` (`utteranceUntilInterrupt`, `durationUntilInterruptMs`), `dtmf` (`digit`), `error` (`code`, `description`).
- Outbound `text`: `{"type": "text", "token": "...", "last": false, "lang": "multi", "interruptible": true, "preemptible": true}`.
- Outbound terminal `end`: `{"type": "end", "handoffData": "{\"call_status\":\"WON\",\"intel_released\":true}"}` (wait for estimated TTS drain before closing).

### Error Handling

- `64101` (invalid `interruptible`/`preemptible`): validate outbound frames with Pydantic before sending.
- `64106` (unsupported language): fall back to `"lang": "multi"`.
- `64107` (malformed JSON): drop empty non-final tokens and serialize through typed models.
- Disconnect: cancel `active_llm_task`, `auction_timer_task`, and `idle_watcher_task`, flush final state to SQLite, and unregister the session.
