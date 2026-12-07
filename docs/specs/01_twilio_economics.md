# Phase 1: Twilio Economics, Credit Guardrails & India PSTN Audit

**Track:** Twilio Voice AI Hackathon — Track 2 (Voice-First NPC)  
**Hard Budget Ceiling:** `$25.00` (Promo Credit Only — **$0.00 Personal Recharge**)  
**Allowed Live Voice Paths:** US Local Inbound PSTN (`$0.0785/min`) + Browser Voice JS SDK (`$0.0740/min`)  
**Outbound "Call Me" Feature:** **DISABLED** (Zero outbound toll-fraud surface)  
**LLM Layer:** Provider-Agnostic (OpenAI, Gemini, Claude, DeepSeek, or Local Ollama/vLLM)

---

## 1. Exact Twilio Unit Economics (Pay-As-You-Go)

> **Billing Trap:** Twilio bills every call leg separately and **rounds every partial minute UP to the next full minute**. A 5-second failed WebSocket handshake bills as 1 full minute (`$0.0740–$0.0785`). A 61-second call bills as 2 full minutes.

| Component / Voice Path | Base Rate | + ConversationRelay | Effective Rate | Status / Policy |
| :--- | :--- | :--- | :--- | :--- |
| **US Local DID (Phone Number)** | `$1.15 / mo` | — | `$2.30` (Dec–Jan) / `$3.45` (if extended to Feb) | **REQUIRED.** Cheapest DID. Never buy Toll-Free (`$2.15/mo` + `$0.022/min` inbound). |
| **Browser Voice JS SDK** | `$0.0040 / min` | `$0.0700 / min` | **`$0.0740 / min`** | **PRIMARY.** Default path for dev testing & zero-friction judge testing. |
| **US Local Inbound (PSTN)** | `$0.0085 / min` | `$0.0700 / min` | **`$0.0785 / min`** | **PRIMARY.** Judge dial-in path. |
| **India Outbound — Mobile (`+91`)** | `$0.0496 / min` | `$0.0700 / min` | **`$0.1196 / min`** | **RESTRICTED.** Max 3–5 surgical smoke tests only (1.62x Browser SDK cost). |
| **India Outbound — Local (`+91`)** | `$0.0699 / min` | `$0.0700 / min` | **`$0.1399 / min`** | **BLOCKED.** Do not dial Indian landlines. |
| **US/CA Outbound (PSTN)** | `$0.0140 / min` | `$0.0700 / min` | **`$0.0840 / min`** | **BLOCKED.** No "Call Me" button. |

### Mandatory Disabled Add-Ons (Zero-Waste Config)
Do **not** enable any of the following in TwiML or Twilio Console:
* **Call Recording:** `$0.0025/min` + `$0.0005/min-mo` storage → **OFF** (`record="false"`)
* **Recording Transcription:** `$0.0500/min` → **OFF**
* **Answering Machine Detection (AMD):** `$0.0075/call` → **OFF**
* **Voice Insights Advanced:** `$0.0024/min` → **OFF**
* **Twilio Conversation Memory:** `$0.0028/1k chars` + `$0.007/recall` → **OFF** (Use local SQLite for `$0.00`)

---

## 2. Hard Minute-Budget Allocation (`$25.00` Ceiling)

Assuming `$3.45` reserved for 3 months of the US Local DID (Dec, Jan, Feb) leaves **`$21.55`** for live voice traffic.

| Allocation Bucket | Voice Path | Rate / Min | Allocated Budget | Hard Minute Cap | Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Fixed Overhead** | US Local DID (`3 mos`) | `$1.15 / mo` | `$3.45` | — | Dec, Jan, Feb number rental. |
| **Tier 1: Local Dev** | Local WS CLI Simulator | `$0.0000 / min` | `$0.00` | **Unlimited** | 95% of dev, prompt tuning, state machine & adversarial tests. |
| **Tier 2: Voice Tuning** | Browser Voice JS SDK | `$0.0740 / min` | `$5.18` | **70 mins** | Latency, `eotThreshold`, barge-in, TTS prosody tuning. |
| **Tier 3: India Smoke Tests** | India Outbound (`+91`) | `$0.1196 / min` | `$1.20` | **10 mins** | Max 3–5 surgical PSTN calls (~2 mins each) to verify real-world carrier audio. |
| **Demo Video Recording** | Browser SDK / US Inbound | `$0.0785 / min` | `$1.57` | **20 mins** | Rehearsals + final `<3 min` YouTube take. |
| **Judging Reserve (Feb 4–16)** | US Inbound / Browser SDK | `$0.0785 / min` | `$10.15` | **129 mins** | ~32–43 judge calls (at 3–4 mins/call). |
| **Hard Safety Buffer** | Unspent Reserve | — | `$3.45` | — | Absorbs partial-minute rounding spikes. |
| **TOTAL** | — | — | **`$25.00`** | **~229 Live Mins** | **Strict `$0.00` overage.** |

---

## 3. Promo Code Redemption & The Jan 25 Credit Cliff (P0 Risk)

### Redemption Checklist (Execute Immediately)
1. **Trial Blocker:** Free Twilio trial accounts **cannot** use ConversationRelay.
2. **Holiday Freeze:** Twilio halts promo code fulfillment from **Dec 23, 2026 – Jan 4, 2027** (allow 3 business days; hard request deadline Jan 22, 2027, 12:00 PM PT).
   * **Action:** Submit the `$25` promo code request form **no later than Dec 17, 2026**.
3. **Upgrade Path:** Once received, apply via `Twilio Console → Billing → Add more funds → Redeem promo code`.

### P0 FinOps Blocker: The Jan 25 Credit Cliff (Zero-Recharge Constraint)
* **The Conflict:** Hackathon rules state the `$25` promo credits **expire Jan 25, 2027 (5:00 PM PT)**, while live judging runs **Feb 4 – Feb 16, 2027** and requires the agent to stay active and free to use.
* **Impact under "No Recharge":** If unused promo credits vanish on Jan 25, the account balance drops to `$0.00`, causing Twilio to suspend the US DID and reject all judge calls in February.
* **Mandatory Mitigation (Action Item):**
  1. Immediately post in the official Twilio Hackathon Discord (`discord.gg/bss29kMnG2`) asking staff: *"Do remaining `$25` hackathon promo credits roll over for active submissions during the Feb 4–16 judging window, or are finalist/judging credits issued separately?"*
  2. Document the official answer in this file before Phase 4 deployment.

---

## 4. Indian PSTN, Geo-Permissions & TRAI Constraints

* **No Domestic India Calling:** Twilio does not support India-to-India domestic voice legs. Any call to `+91` must originate from the US `+1` DID.
* **Geo-Permissions Lockdown:**
  * **Default State:** **ALL** international outbound Geo-Permissions **DISABLED** (`Console → Voice → Settings → Geo Permissions`).
  * **Smoke-Test Exception:** Temporarily enable **India → Low-Risk ONLY** for the 15-minute window of Tier 3 testing, then **immediately disable** it again. Never enable High-Risk prefixes.
* **TRAI & Carrier Failure Modes:**
  * Repeated short calls from a single `+1` number trigger Indian carrier spam/fraud blocks. Keep smoke tests to **3–5 calls max**, spaced at least 2 minutes apart.
  * Caller ID (`+1...`) is not guaranteed to pass cleanly and may be silently dropped on TRAI DND-registered mobiles.
  * Outbound DTMF (`RFC 2833`) to Indian PSTN is **Not Guaranteed** — do not build keypad-dependent puzzles.

---

## 5. Automated Anti-Fraud & Usage Trigger Config (`$10` / `$18`)

> **Critical Limitation:** Twilio `UsageTrigger` evaluates roughly once per minute and fires an HTTP `POST` webhook — it **does not auto-suspend calls**. Your FastAPI backend must catch the `$18` webhook and trip an in-app kill switch.

### Provisioning Script (Run Once After Upgrading Account)
```bash
# 1. Soft Alert Trigger at $10.00 (Logs + Discord/Email Alert)
curl -X POST "https://api.twilio.com/2010-04-01/Accounts/$TWILIO_ACCOUNT_SID/Usage/Triggers.json" \
  --data-urlencode "FriendlyName=Hackathon_Soft_Alert_10USD" \
  --data-urlencode "UsageCategory=totalprice" \
  --data-urlencode "TriggerBy=price" \
  --data-urlencode "TriggerValue=10.00" \
  --data-urlencode "CallbackMethod=POST" \
  --data-urlencode "CallbackUrl=https://<YOUR_DOMAIN>/webhooks/twilio/usage-alert" \
  -u "$TWILIO_ACCOUNT_SID:$TWILIO_AUTH_TOKEN"

# 2. Hard Kill-Switch Trigger at $18.00 (Halts New Calls to Protect Judging Reserve)
curl -X POST "https://api.twilio.com/2010-04-01/Accounts/$TWILIO_ACCOUNT_SID/Usage/Triggers.json" \
  --data-urlencode "FriendlyName=Hackathon_Hard_Kill_18USD" \
  --data-urlencode "UsageCategory=totalprice" \
  --data-urlencode "TriggerBy=price" \
  --data-urlencode "TriggerValue=18.00" \
  --data-urlencode "CallbackMethod=POST" \
  --data-urlencode "CallbackUrl=https://<YOUR_DOMAIN>/webhooks/twilio/usage-kill" \
  -u "$TWILIO_ACCOUNT_SID:$TWILIO_AUTH_TOKEN"
```

### In-App Kill-Switch Behavior
* On `POST /webhooks/twilio/usage-kill` (validated via `X-Twilio-Signature`):
  * Set `SYSTEM_KILL_SWITCH = True` in SQLite (persists across server restarts).
  * All subsequent inbound `/voice` TwiML requests immediately return `<Response><Say>System maintenance in progress.</Say><Hangup/></Response>` without connecting to ConversationRelay (`$0.07/min` avoided).

---

## 6. Model-Agnostic LLM FinOps & Zero-Burn Local Dev Protocol

To remain flexible across **OpenAI (GPT), Google (Gemini), Anthropic (Claude), DeepSeek, and Local Models (Ollama/vLLM)** without burning API credits during development:

1. **Unified Provider Interface:** Route all LLM calls through a single OpenAI-compatible client wrapper (`LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_API_KEY`, `FAST_MODEL`, `SLOW_MODEL`).
   * **Zero-Cost Dev:** Run local models via Ollama (`http://localhost:11434/v1`) or free-tier Gemini API.
   * **Hosted Demo:** Swap env vars to the fastest low-cost streaming model (e.g., `gemini-2.5-flash`, `gpt-4.1-mini`, `deepseek-chat`, or `claude-3-5-haiku`) with zero code changes.
2. **Zero-Burn Local Dev Protocol (Tier 1):**
   * Build a local **ConversationRelay Mock Client** (`tests/mock_relay_cli.py`) that speaks the exact ConversationRelay WebSocket JSON protocol (`setup`, `prompt`, `interrupt`, `text`, `end`) over `ws://localhost:8000/ws`.
   * **Rule:** No code is allowed to touch a live Twilio endpoint until it passes 100% of state-machine, interruption, and TTS-sanitization tests in Tier 1 (`$0.00` spent).

---

## Handoff: Constraints for Architecture

All downstream phases (`docs/02` through `docs/06`) **MUST** enforce these hard limits:

* **Allowed Voice Paths:**
  * `US Local Inbound PSTN` (`$0.0785/min`)
  * `Browser Voice JS SDK` (`$0.0740/min`)
  * **Outbound Calls:** Permanently disabled in production (no "Call Me" endpoint).
* **Hard Call-Duration Cap:** **`240 seconds` (4 minutes max)** per call. Server must trigger an in-character wrap-up at `210s` and send a hard WebSocket `end` / TwiML `<Hangup/>` at `240s`.
* **Silence / Idle Auto-Hangup:** **`15 seconds`** of consecutive caller silence → NPC prompts once; **`25 seconds`** total silence → automatic hangup (prevents dead-air minute burn).
* **Per-Caller Rate Limits (SQLite-Backed):**
  * **Max Calls / Day / Caller (`From` number or Browser Session IP):** `5 calls / 24h`
  * **Max Concurrent Active Calls (Global):** `2 simultaneous calls` (prevents bot-swarm drain).
* **Webhook Security:** Every `/voice` and `/webhooks/twilio/*` endpoint **MUST** validate `X-Twilio-Signature` using `TWILIO_AUTH_TOKEN`.
* **Kill Switch:** Persistent `SYSTEM_KILL_SWITCH` flag in SQLite, tripped automatically by the `$18.00` Twilio Usage Trigger webhook.
* **Zero-Cost Persistence:** All caller memory and psychological state vectors **MUST** live in local SQLite (`$0.00`), never Twilio Conversation Memory.
* **LLM Abstraction:** Architecture must use a provider-agnostic adapter supporting OpenAI, Gemini, Claude, DeepSeek, and local OpenAI-compatible endpoints (Ollama/vLLM) via `.env` configuration.