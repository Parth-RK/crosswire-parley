# Phase 1: Telephony Routing, Security Guardrails & Usage Circuit-Breakers

**Track:** Twilio Voice AI Hackathon — Track 2 (Voice-First NPC)  
**Supported Live Voice Paths:** Browser Voice JS SDK (`client_type="browser_sdk"`) + US Local Inbound PSTN (`client_type="us_pstn"`)  
**Outbound "Call Me" Feature:** **DISABLED** (Zero outbound toll-fraud surface)  
**LLM Layer:** Provider-Agnostic (Gemini, OpenAI, Anthropic, DeepSeek, or Local Ollama/vLLM via LiteLLM)

---

## 1. Supported Voice Paths & Media Policy

* **Browser Voice JS SDK (Primary):** WebRTC audio directly from the Companion UI via short-lived `VoiceGrant` JWTs (`GET /token`, IP rate-limited). Runs alongside real-time telemetry and the encrypted intel terminal.
* **US Local Inbound PSTN (Primary Dial-In):** Callers dial the configured US `+1` DID directly; `POST /twiml` routes to `<ConversationRelay>` with Deepgram `nova-3-general` STT and ElevenLabs v4 TTS (`language="multi"`).
* **Outbound Calls (Disabled):** The backend exposes zero outbound-dial endpoints, eliminating automated outbound spam and toll-fraud vectors.

### Clean Media Path Configuration
Keep extraneous Twilio pipeline add-ons disabled:
* **Call Recording:** **OFF** (`record="false"`)
* **Recording Transcription:** **OFF**
* **Answering Machine Detection (AMD):** **OFF**
* **Voice Insights Advanced:** **OFF**
* **Twilio Conversation Memory:** **OFF** (All caller history and state vectors persist in local SQLite WAL.)

---

## 2. PSTN Geo-Permissions & Regional Carrier Notes

* **Default Geo-Permissions:** International outbound Geo-Permissions stay **DISABLED** in Twilio Console (`Voice → Settings → Geo Permissions`) since Crosswire Parley operates inbound-only.
* **Carrier Reliability Rules:**
  * Repeated rapid calls can trigger carrier spam filters during PSTN QA tests; space manual verification calls apart cleanly.
  * Keep puzzle/win progression completely voice-first—DTMF (`*`, `#`, digits) stays an optional in-character probe rather than a required gate, avoiding `RFC 2833` carrier compatibility issues.

---

## 3. Automated Usage Triggers & Persistent Kill Switch

> **Architecture Note:** Twilio `UsageTrigger` evaluates periodically and sends an HTTP `POST` webhook—it **does not auto-terminate calls**. The FastAPI backend validates `X-Twilio-Signature` on `POST /twilio/usage-trigger` and flips a persistent SQLite circuit-breaker when usage reaches the configured threshold.

### Provisioning Script
```bash
# 1. Soft Alert Trigger
curl -X POST "https://api.twilio.com/2010-04-01/Accounts/$TWILIO_ACCOUNT_SID/Usage/Triggers.json" \
  --data-urlencode "FriendlyName=CrosswireParley_Soft_Alert" \
  --data-urlencode "UsageCategory=totalprice" \
  --data-urlencode "TriggerBy=price" \
  --data-urlencode "TriggerValue=${USAGE_ALERT_USD:-10.00}" \
  --data-urlencode "CallbackMethod=POST" \
  --data-urlencode "CallbackUrl=https://<PUBLIC_HOST>/twilio/usage-trigger" \
  -u "$TWILIO_ACCOUNT_SID:$TWILIO_AUTH_TOKEN"

# 2. Hard Kill-Switch Trigger
curl -X POST "https://api.twilio.com/2010-04-01/Accounts/$TWILIO_ACCOUNT_SID/Usage/Triggers.json" \
  --data-urlencode "FriendlyName=CrosswireParley_Hard_Kill" \
  --data-urlencode "UsageCategory=totalprice" \
  --data-urlencode "TriggerBy=price" \
  --data-urlencode "TriggerValue=${USAGE_KILL_SWITCH_USD:-18.00}" \
  --data-urlencode "CallbackMethod=POST" \
  --data-urlencode "CallbackUrl=https://<PUBLIC_HOST>/twilio/usage-trigger" \
  -u "$TWILIO_ACCOUNT_SID:$TWILIO_AUTH_TOKEN"
```

### In-App Kill-Switch Behavior
* On `POST /twilio/usage-trigger` with `TriggerValue >= USAGE_KILL_SWITCH_USD` (validated via `X-Twilio-Signature` in production):
  * Persist `kill_switch_active = 'true'` in SQLite (`system_flags`), surviving server restarts.
  * All subsequent `/twiml` requests immediately return an in-character `<Response><Say>...</Say><Hangup/></Response>` without opening ConversationRelay sessions.

---

## 4. Model-Agnostic LLM Abstraction & Offline Dev Protocol

All inference flows through `LiteLLMGateway` (`FAST_MODEL` and `EVAL_MODEL`) or an injected `LLMGateway` implementation:
* **Local / Air-Gapped Dev:** Use the offline CLI harness (`--offline`) or run local OpenAI/Ollama endpoints (`ollama_chat/llama3.1:8b`, `vLLM`, `LM Studio`).
* **Cloud Deployment:** Hot-swap `.env` model strings (`gemini/gemini-2.5-flash`, `openai/gpt-4.1-mini`, `anthropic/claude-3-5-haiku`) with zero code changes.
* **Verification Gate:** Validate all state-machine math, barge-in recovery, TTS sanitization, and signature checks in Tier 1 before routing live voice traffic.

---

## Handoff: Architectural Invariants

Downstream specs enforce these runtime protections:

* **Allowed Voice Paths:** Inbound `us_pstn` + WebRTC `browser_sdk` (outbound calls disabled).
* **PSTN Duration Cap:** Default `PSTN_MAX_DURATION_SEC=240` on inbound PSTN calls; tier limits (`180s`–`420s`) on Browser SDK.
* **Silence / Idle Auto-Hangup:** `IDLE_SILENCE_WARN_SEC` (`15s`) prompt → `IDLE_SILENCE_HANGUP_SEC` (`30s`) clean hangup.
* **Per-Caller & Global Caps (SQLite + Memory):**
  * `MAX_DAILY_SECONDS_PER_CALLER` (`600s` / 24h UTC across chapters)
  * `MAX_CONCURRENT_CALLS` (`3` simultaneous active calls)
  * `TOKEN_RATE_LIMIT_PER_HOUR` (`10` token mints per IP per hour)
* **Webhook Security:** `ENVIRONMENT=production` requires `X-Twilio-Signature` validation on HTTP webhooks and `/ws/relay`.
* **Circuit-Breaker:** Persistent `kill_switch_active` flag in SQLite.
* **Self-Contained Persistence:** All caller memory and state vectors live in local SQLite WAL.
