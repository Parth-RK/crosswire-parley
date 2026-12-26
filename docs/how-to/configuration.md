# Configuring Local & Online Services

Crosswire Parley separates deterministic game state (`domain/`), orchestration (`application/`), and vendor I/O (`infrastructure/`). Every external dependency is configured through `.env` (validated by `Settings` in `backend/src/app/bootstrap/config.py`) and falls into clear **compulsory** vs **optional** buckets depending on how you run the engine.

---

## 1. Configuration Matrix by Run Mode

| Run Mode | Compulsory Services | Optional Services |
| :--- | :--- | :--- |
| **Offline CLI Simulator & Test Suite** | Python 3.11+, local SQLite (`SQLITE_PATH`, auto-created), JSON chapter (`chapters/*.json`) | Everything else (Twilio, cloud LLMs, Node/Vite) |
| **Local UI + Offline / Local LLM (Text/WS)** | Python 3.11+, Node 20+, local SQLite, local LLM (`Ollama` / `vLLM` / `LM Studio`) via `FAST_MODEL` & `EVAL_MODEL` | Cloud LLM keys, Twilio PSTN DID |
| **Live Browser Voice (`@twilio/voice-sdk`)** | `PUBLIC_HOST` (public HTTPS/WSS URL or tunnel), `TWILIO_ACCOUNT_SID`, `TWILIO_API_KEY_SID`, `TWILIO_API_KEY_SECRET`, `TWILIO_TWIML_APP_SID`, `TWILIO_AUTH_TOKEN` (prod), plus 1 LLM provider (cloud or local) | `TWILIO_PHONE_NUMBER` (PSTN only), ElevenLabs custom voice IDs (defaults work in sandbox; real IDs required by ConversationRelay in production), Usage Trigger webhooks |
| **Full Production (Browser SDK + US PSTN)** | All Browser Voice variables **plus** `TWILIO_PHONE_NUMBER`, `ENVIRONMENT=production`, ElevenLabs `VOICE_ID_*` library IDs, HTTPS/WSS reverse proxy | Twilio Usage Trigger webhooks (`USAGE_ALERT_USD` / `USAGE_KILL_SWITCH_USD`), secondary LLM provider keys |

---

## 2. Environment Variables: Compulsory vs Optional

Copy `.env.example` to `.env` at the repository root. Never commit `.env`.

### A. Core Server & Persistence

| Variable | Status | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `PUBLIC_HOST` | **Compulsory for Twilio WebRTC/PSTN** | `localhost:8000` | Public hostname[:port] without scheme; builds `https://{PUBLIC_HOST}/twilio/call-status` and `wss://{PUBLIC_HOST}/ws/relay` for TwiML & signature checks. |
| `ENVIRONMENT` | **Compulsory in prod** | `development` | `development` skips `X-Twilio-Signature` checks for local curl/WS tests. Set `production` on public hosts to enforce cryptographic validation (`HTTP 403` / `WS 1008`). |
| `SQLITE_PATH` | Optional (auto-created) | `./data/broker.db` | Local SQLite WAL file path (`docker-compose.yml` sets `/data/broker.db` on a persistent volume). |
| `CHAPTERS_DIR` | Optional | Auto-resolved `chapters/` | Override folder containing declarative `*.json` chapter files. |
| `DEFAULT_CHAPTER_ID` | Optional | `the_broker` | Default chapter served if caller/UI omits `chapter_id`. |

### B. LLM Providers (LiteLLM Dual-Path)

`LiteLLMGateway` reads `FAST_MODEL` (streaming reply) and `EVAL_MODEL` (JSON intent/contradiction classifier). At least **one** provider is compulsory unless you pass `--offline` to the CLI harness.

| Variable | Status | Default | Notes |
| :--- | :--- | :--- | :--- |
| `FAST_MODEL` | **Compulsory (online/local LLM)** | `gemini/gemini-2.5-flash` | Any LiteLLM streaming model string (e.g. `gemini/gemini-2.5-flash`, `openai/gpt-4.1-mini`, `anthropic/claude-3-5-haiku`, `ollama_chat/llama3.1:8b`). |
| `EVAL_MODEL` | **Compulsory (online/local LLM)** | `gemini/gemini-2.5-flash` | Any LiteLLM model supporting `response_format={"type": "json_object"}` (can differ from `FAST_MODEL`). |
| `GEMINI_API_KEY` | Compulsory if using `gemini/...` | `""` | Google AI Studio / Gemini API key. |
| `OPENAI_API_KEY` | Compulsory if using `openai/...` | `""` | OpenAI (or compatible endpoint) API key. |
| `ANTHROPIC_API_KEY` | Compulsory if using `anthropic/...` | `""` | Anthropic Claude API key. |
| `OLLAMA_API_BASE` / `OPENAI_API_BASE` | Optional (local inference) | Standard localhost ports | Read directly by LiteLLM when routing to Ollama (`http://localhost:11434`) or vLLM/LM Studio OpenAI-compatible servers. |

### C. Twilio Voice & ConversationRelay

Only needed when enabling live voice audio over **Browser Voice JS SDK** or **US PSTN**.

| Variable | Browser SDK | US PSTN | Purpose |
| :--- | :--- | :--- | :--- |
| `TWILIO_ACCOUNT_SID` | **Compulsory** | **Compulsory** | Twilio Account SID (`AC...`). Needed to mint Voice `AccessToken` JWTs and authenticate Usage Triggers. |
| `TWILIO_AUTH_TOKEN` | **Compulsory (prod)** | **Compulsory (prod)** | Used by `RequestValidator` to verify `X-Twilio-Signature` on `/twiml`, `/voice`, `/twilio/*`, and `/ws/relay`. |
| `TWILIO_API_KEY_SID` | **Compulsory** | Optional | API Key SID (`SK...`) used by `GET /token` to sign Browser SDK JWTs. |
| `TWILIO_API_KEY_SECRET` | **Compulsory** | Optional | Secret paired with `TWILIO_API_KEY_SID`. |
| `TWILIO_TWIML_APP_SID` | **Compulsory** | Optional | TwiML App SID (`AP...`) whose **Voice Request URL** points to `https://{PUBLIC_HOST}/twiml`. |
| `TWILIO_PHONE_NUMBER` | Optional | **Compulsory** | Purchased US Local DID (`+1...`) whose **A Call Comes In** webhook points to `https://{PUBLIC_HOST}/twiml`. |

### D. ElevenLabs v4 Voices (Optional Overrides)

`chapters/*.json` or `.env` can specify ElevenLabs `VOICE_ID-MODEL-SPEED_STABILITY_SIMILARITY` strings for `ConversationRelay` (`ttsProvider="ElevenLabs"`, `transcriptionProvider="Deepgram"`, `speechModel="nova-3-general"`, `language="multi"`). Note: automatic `language="multi"` requires pairing `Deepgram` + `ElevenLabs` on ConversationRelay.

- `VOICE_ID_EASY`, `VOICE_ID_MEDIUM`, `VOICE_ID_HARD`, `VOICE_ID_HELL` — optional overrides if not specified per tier in `chapters/*.json`. Replace placeholder `xxxxxxxx-...` values with active Twilio/ElevenLabs voice library IDs before dialing live calls.

### E. FinOps, Rate Limits & Telemetry (All Optional Defaults)

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `MAX_CONCURRENT_CALLS` | `3` | Global active call cap in `SessionRegistry`. |
| `MAX_DAILY_SECONDS_PER_CALLER` | `600` | Cross-chapter daily talk-time limit per `caller_id` (UTC reset). |
| `TOKEN_RATE_LIMIT_PER_HOUR` | `10` | Per-IP sliding-window limit on `GET /token`. |
| `PSTN_MAX_DURATION_SEC` | `240` | Hard duration cap for inbound `us_pstn` calls. |
| `IDLE_SILENCE_WARN_SEC` / `IDLE_SILENCE_HANGUP_SEC` | `15` / `30` | Dead-air warning and automatic hangup thresholds. |
| `USAGE_ALERT_USD` / `USAGE_KILL_SWITCH_USD` | `10.00` / `18.00` | Thresholds evaluated by `POST /twilio/usage-trigger` to log alerts and trip the persistent `kill_switch_active` SQLite flag. |
| `TELEMETRY_LOG_LATENCY` / `LATENCY_TARGET_TTFB_MS` / `LATENCY_WARN_TTFB_MS` | `true` / `800` / `1200` | Structured per-turn latency logging thresholds. |

---

## 3. Configuring Local Services

### Local LLM Inference (Ollama / vLLM / LM Studio)

1. Start your local model server, for example Ollama with a JSON-capable instruction model:
   ```bash
   ollama serve
   ollama pull llama3.1:8b
   ```
2. Point LiteLLM in `.env` at the local runtime:
   ```ini
   FAST_MODEL=ollama_chat/llama3.1:8b
   EVAL_MODEL=ollama_chat/llama3.1:8b
   ```
   Or for vLLM / LM Studio exposing an OpenAI-compatible `/v1` server:
   ```ini
   FAST_MODEL=openai/your-local-model
   EVAL_MODEL=openai/your-local-model
   OPENAI_API_BASE=http://localhost:8001/v1
   OPENAI_API_KEY=local-dev
   ```
3. Verify both the streaming path and JSON evaluator against the CLI adversarial suite:
   ```bash
   cd backend
   python -m app.interfaces.cli.harness --adversarial
   ```

> **Tip:** Pick a quantized 7B–14B instruction model (`llama3.1:8b`, `qwen2.5:14b`, `gemma2:9b`) that reliably obeys `response_format={"type": "json_object"}` so the Slow evaluator classifies intents without falling back to `VAGUE_OR_STALL`.

### Local Backend, Frontend Proxy & SQLite WAL

- **Backend:** `uvicorn app.main:app --reload --port 8000` (auto-initializes `SQLITE_PATH` with WAL pragmas on first boot).
- **Frontend:** `npm run dev` in `frontend/` proxies `/token`, `/api`, `/twiml`, `/voice`, `/twilio`, `/health`, and `/ws` directly to `http://localhost:8000` (override target with `BROKER_BACKEND_URL`).
- **HTTPS Tunnel for Local Twilio Testing:** Run `ngrok http 8000` (or `cloudflared tunnel --url http://localhost:8000`), set `PUBLIC_HOST=<your-tunnel-host>` in `.env`, and point your Twilio TwiML App + Phone Number webhooks at `https://<your-tunnel-host>/twiml`.

---

## 4. Configuring Online Cloud Services

1. **Cloud LLMs:** Set `FAST_MODEL` / `EVAL_MODEL` and the matching API key (`GEMINI_API_KEY`, `OPENAI_API_KEY`, or `ANTHROPIC_API_KEY`) in `.env`. You can mix models (e.g., ultra-low-latency streaming model on `FAST_MODEL`, high-accuracy classifier on `EVAL_MODEL`).
2. **Twilio Cloud Telephony & ConversationRelay:** Configure your US Local DID, TwiML App, Voice API Key (`SK...`), `TWILIO_AUTH_TOKEN`, `VOICE_ID_*`, and optional Usage Trigger circuit-breakers as detailed in [Deployment & Twilio Wiring](deployment_and_twilio.md).
3. **Production Deployment:** Set `ENVIRONMENT=production` and `PUBLIC_HOST=<your-domain>` in `.env`, then run `docker compose up --build -d` behind TLS termination so `wss://{PUBLIC_HOST}/ws/relay` and `X-Twilio-Signature` validation operate end-to-end.
