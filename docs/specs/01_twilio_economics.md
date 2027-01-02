# `docs/specs/01_twilio_economics.md`: Telephony Routing, Security & Usage Circuit-Breakers

This spec defines how live voice traffic enters the system, which Twilio add-ons stay off, how spend circuit-breakers work, and what FinOps and security invariants every downstream layer must enforce.

## 1. Voice Paths & Media Policy

- Browser Voice JS SDK (`client_type="browser_sdk"`): primary path. Mints short-lived (`1800s`) Twilio `VoiceGrant` JWTs plus HMAC `ui_token` credentials via `GET /token` (per-IP rate-limited). Runs alongside live telemetry and post-win artifact verification.
- US Local Inbound PSTN (`client_type="us_pstn"`): callers dial a configured `+1` DID directly. `POST /twiml` (and alias `POST /voice`) returns `<ConversationRelay>` TwiML with Deepgram `nova-3-general` STT and ElevenLabs v4 TTS (`language="multi"`).
- Outbound calling: disabled. Do not expose outbound-dial endpoints, keeping the toll-fraud surface empty. Keep Twilio international outbound Geo-Permissions off in the console.

Keep extraneous Twilio pipeline add-ons off to cut latency and per-minute cost:
- Call Recording: off
- Recording Transcription: off
- Answering Machine Detection (AMD): off
- Voice Insights Advanced: off
- Twilio Conversation Memory: off (caller history and state vectors stay in local SQLite WAL)

DTMF (`*`, `#`, digits) must remain optional for negotiation so carrier `RFC 2833` quirks never block a win. Voice verification of the escrow PIN works on PSTN without requiring keypad input.

## 2. Usage Triggers & Persistent Kill Switch

Twilio `UsageTrigger` checks account spend periodically and fires an HTTP `POST` webhook; it does not hang up active calls by itself. The backend must verify `X-Twilio-Signature` in production on `POST /twilio/usage-trigger` and flip a persistent SQLite flag when spend crosses the configured ceiling.

### Provisioning Method (PowerShell)

Replace `<PUBLIC_HOST>` with the bare hostname serving TLS webhooks:

```powershell
$auth = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("$env:TWILIO_ACCOUNT_SID`:$env:TWILIO_AUTH_TOKEN"))
$headers = @{ Authorization = "Basic $auth" }
$url = "https://api.twilio.com/2010-04-01/Accounts/$env:TWILIO_ACCOUNT_SID/Usage/Triggers.json"

# 1. Soft alert trigger
Invoke-RestMethod -Method Post -Uri $url -Headers $headers -Body @{
  FriendlyName   = "CrosswireParley_Soft_Alert"
  UsageCategory  = "totalprice"
  TriggerBy      = "price"
  TriggerValue   = "10.00"
  CallbackMethod = "POST"
  CallbackUrl    = "https://<PUBLIC_HOST>/twilio/usage-trigger"
}

# 2. Hard kill-switch trigger
Invoke-RestMethod -Method Post -Uri $url -Headers $headers -Body @{
  FriendlyName   = "CrosswireParley_Hard_Kill"
  UsageCategory  = "totalprice"
  TriggerBy      = "price"
  TriggerValue   = "18.00"
  CallbackMethod = "POST"
  CallbackUrl    = "https://<PUBLIC_HOST>/twilio/usage-trigger"
}
```

### Kill-Switch Behavior

- When `TriggerValue >= USAGE_KILL_SWITCH_USD` (or `CurrentValue >= USAGE_KILL_SWITCH_USD`), persist `kill_switch_active = 'true'` in `system_flags` so the lock survives restarts.
- Return `<Response><Say>...</Say><Hangup/></Response>` on subsequent `/twiml` and `/voice` requests without opening ConversationRelay sessions.
- Return HTTP `503` on `POST /api/custom-story` while the kill switch is active.
- Log a warning at `USAGE_ALERT_USD` and respond `204` to valid webhooks.

## 3. Model-Agnostic LLM Layer

All LLM calls go through the `LLMGateway` / `StoryGenerator` ports (implemented by `LiteLLMGateway` in production and `OfflineLLMGateway` in tests/offline CLI):
- Use `FAST_MODEL` for streaming speech and `EVAL_MODEL` for structured JSON evaluation and custom-story generation.
- Support switching providers via `.env` (`gemini/...`, `openai/...`, `anthropic/...`, `ollama_chat/...`) with no code edits.
- Pass `reasoning_effort="none"` only when `DISABLE_THINKING=true` and the model prefix is `gemini/`, `openai/`, or `vertex_ai/`.
- Verify state math, barge-in handling, sanitization, escrow guards, and signature checks offline before routing live calls.

## 4. Runtime Invariants

- Allowed paths: inbound `us_pstn` and WebRTC `browser_sdk` only.
- Duration caps: tier timers (`180s`–`420s`) on browser calls; `PSTN_MAX_DURATION_SEC` (`240s` default) on `us_pstn`.
- Idle silence: warn at `IDLE_SILENCE_WARN_SEC` (`15s`), hang up at `IDLE_SILENCE_HANGUP_SEC` (`30s`).
- Per-caller and global caps:
  - `MAX_DAILY_SECONDS_PER_CALLER` (`600s` per UTC day across chapters; copied on identity rotation so resetting identity cannot bypass the quota)
  - `MAX_CONCURRENT_CALLS` (`3` active sessions)
  - `TOKEN_RATE_LIMIT_PER_HOUR` (`10` requests per IP on `GET /token`)
  - `STORY_RATE_LIMIT_PER_HOUR` (`5` requests per IP on `POST /api/custom-story`)
  - Identity rotation limit (`10` requests per IP per hour)
- Security: when `ENVIRONMENT=production`, enforce `X-Twilio-Signature` on HTTP webhooks (`403`) and `/ws/relay` (`1008`). Require HMAC `ui_token` (signed with `UI_TOKEN_SECRET`, falling back to `TWILIO_AUTH_TOKEN`) on `/ws/ui/{caller_id}` and `POST /api/deal/stage-escrow`.
- Persistence: keep all caller state, memory, custom stories, and escrow audit records in local SQLite WAL.
