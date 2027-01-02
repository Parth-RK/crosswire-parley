# Configuring Local & Online Services

Every runtime setting lives in `.env` at the repo root and is validated by `Settings` in `backend/src/app/bootstrap/config.py`. Restart `uvicorn` fully whenever you edit `.env`, since `--reload` watches Python files only.

## 1. Configuration Matrix by Run Mode

| Run Mode | Required | Optional |
| :--- | :--- | :--- |
| Offline CLI & Tier-1 Tests | Python 3.11+, local SQLite (`SQLITE_PATH`, auto-created), `chapters/*.json` | Twilio, cloud LLMs, Node/Vite |
| Local UI + Local LLM (Ollama / vLLM / LM Studio) | Python 3.11+, Node 20+, local SQLite, running local model server (`FAST_MODEL` & `EVAL_MODEL`) | Cloud LLM keys, Twilio PSTN DID |
| Live Browser Voice (`@twilio/voice-sdk`) | `PUBLIC_HOST`, `TWILIO_ACCOUNT_SID`, `TWILIO_API_KEY_SID`, `TWILIO_API_KEY_SECRET`, `TWILIO_TWIML_APP_SID`, `TWILIO_AUTH_TOKEN` (prod), 1 LLM provider | `TWILIO_PHONE_NUMBER` (PSTN console routing only), ElevenLabs `VOICE_ID_*` (blank omits `voice` so Twilio picks a default ElevenLabs voice), Usage Trigger webhooks |
| Production (Browser SDK + US PSTN) | All Browser Voice variables, `ENVIRONMENT=production`, `UI_TOKEN_SECRET`, HTTPS/WSS reverse proxy | `TWILIO_PHONE_NUMBER` (reference only), ElevenLabs `VOICE_ID_*`, Usage Trigger webhooks, secondary LLM keys |

## 2. Environment Variables

Copy `.env.example` to `.env` (`Copy-Item .env.example .env` in PowerShell). Never commit `.env`.

### Server & Chapters

| Variable | Status | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `PUBLIC_HOST` | Required for Twilio | `localhost:8000` | Bare `hostname[:port]` without `https://` or `wss://`; builds callback URLs and signature targets. |
| `ENVIRONMENT` | Required in prod | `development` | `development` skips `X-Twilio-Signature` validation; `production` enforces HTTP `403` and WS `1008`. |
| `UI_TOKEN_SECRET` | Recommended in prod | Falls back to `TWILIO_AUTH_TOKEN` (or random dev secret) | HMAC secret signing `ui_token` for `/ws/ui/{caller_id}` and `POST /api/deal/stage-escrow`. |
| `SQLITE_PATH` | Optional | `./data/broker.db` | SQLite WAL file path (`docker-compose.yml` mounts `/data/broker.db`). |
| `CHAPTERS_DIR` | Optional | Auto-resolved `chapters/` | Override folder for `*.json` chapter files. |
| `DEFAULT_CHAPTER_ID` | Optional | `the_broker` | Default chapter served when `chapter_id` is omitted or unknown. |

### LiteLLM Dual-Path Models

| Variable | Status | Default | Notes |
| :--- | :--- | :--- | :--- |
| `FAST_MODEL` | Required (non-offline) | `gemini/gemini-2.5-flash` | Any LiteLLM streaming model (`gemini/...`, `openai/...`, `anthropic/...`, `ollama_chat/...`). |
| `EVAL_MODEL` | Required (non-offline) | `gemini/gemini-2.5-flash` | JSON-capable evaluator and custom-story generator; can differ from `FAST_MODEL`. |
| `FAST_MAX_TOKENS` | Optional | `100` | Token cap for fast spoken replies (`StreamingSanitizer` still enforces a 28-word hard ceiling). |
| `EVAL_MAX_TOKENS` | Optional | `350` | Prevents mid-JSON truncation on the slow evaluator. |
| `EVAL_WAIT_MS` | Optional | `550` | Wait budget before fast speech falls back to prior state (`1200ms` near terminal states). |
| `DISABLE_THINKING` | Optional | `true` | Sends `reasoning_effort="none"` on models starting with `gemini/`, `openai/`, or `vertex_ai/` only (`ollama_chat/` and `anthropic/` are untouched). Note: `gemma-4-31b-it` rejects `thinkingBudget=0` with HTTP `400`; use `gemini/gemini-2.5-flash` or set `DISABLE_THINKING=false`. |
| `GEMINI_API_KEY` | If using `gemini/...` | `""` | Google AI Studio / Gemini key. |
| `OPENAI_API_KEY` | If using `openai/...` | `""` | OpenAI or compatible endpoint key. |
| `ANTHROPIC_API_KEY` | If using `anthropic/...` | `""` | Anthropic Claude key. |
| `OLLAMA_API_BASE` / `OPENAI_API_BASE` | Local inference | Standard localhost ports | Read directly by LiteLLM for Ollama (`http://localhost:11434`) or vLLM/LM Studio. |

### Twilio Voice & ConversationRelay

| Variable | Browser SDK | US PSTN | Purpose |
| :--- | :--- | :--- | :--- |
| `TWILIO_ACCOUNT_SID` | Required | Required | Account SID (`AC...`) for JWT minting and Usage Triggers. |
| `TWILIO_AUTH_TOKEN` | Required (prod) | Required (prod) | Verifies `X-Twilio-Signature` on HTTP webhooks and `/ws/relay`, and acts as fallback HMAC secret for `ui_token`. |
| `TWILIO_API_KEY_SID` / `TWILIO_API_KEY_SECRET` | Required | Optional | API Key pair (`SK...`) signing Browser SDK tokens in `GET /token`. |
| `TWILIO_TWIML_APP_SID` | Required | Optional | TwiML App (`AP...`) whose Voice Request URL points to `https://{PUBLIC_HOST}/twiml`. |
| `TWILIO_PHONE_NUMBER` | Optional | Reference only | US Local DID (`+1...`). Declared in `Settings`, not read by backend runtime; incoming call routing is configured in the Twilio Console. |

### Voice IDs (Optional)

Leave `VOICE_ID_EASY`, `VOICE_ID_MEDIUM`, `VOICE_ID_HARD`, and `VOICE_ID_HELL` blank (or prefixed with `xxxxxxxx-`) to omit the `voice` attribute while keeping `ttsProvider="ElevenLabs"`. Twilio then picks its default ElevenLabs voice (required for `language="multi"`). To pin a specific ElevenLabs v4 voice, set `VOICE_ID-v4-SPEED_STABILITY_SIMILARITY`.

### FinOps, Rate Limits & Telemetry

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `MAX_CONCURRENT_CALLS` | `3` | Global active call cap in `SessionRegistry`. |
| `MAX_DAILY_SECONDS_PER_CALLER` | `600` | Cross-chapter daily limit per `caller_id` (UTC reset; copied on identity rotation). |
| `TOKEN_RATE_LIMIT_PER_HOUR` | `10` | Per-IP limit on `GET /token`. |
| `STORY_RATE_LIMIT_PER_HOUR` | `5` | Per-IP limit on `POST /api/custom-story`. |
| `PSTN_MAX_DURATION_SEC` | `240` | Hard duration cap for inbound `us_pstn` calls. |
| `IDLE_SILENCE_WARN_SEC` / `IDLE_SILENCE_HANGUP_SEC` | `15` / `30` | Dead-air warning and hangup thresholds. |
| `USAGE_ALERT_USD` / `USAGE_KILL_SWITCH_USD` | `10.00` / `18.00` | Thresholds checked by `POST /twilio/usage-trigger`. |
| `TELEMETRY_LOG_LATENCY` / `LATENCY_TARGET_TTFB_MS` / `LATENCY_WARN_TTFB_MS` | `true` / `800` / `1200` | Per-turn latency logging thresholds. |

`POST /api/caller-identity/rotate` has a hardcoded `10/hr` per-IP limit in `backend/src/app/bootstrap/container.py`.

## 3. Running Local LLMs (Ollama / vLLM / LM Studio)

Neither FastAPI nor LiteLLM starts Ollama automatically. Start the server and pull a JSON-reliable model before dialing:

```powershell
ollama serve
ollama pull qwen2.5:14b   # or llama3.1:8b / gemma2:9b
```

Update `.env` and restart `uvicorn`:

```ini
FAST_MODEL=ollama_chat/qwen2.5:14b   # or keep gemini/gemini-2.5-flash for lower latency
EVAL_MODEL=ollama_chat/qwen2.5:14b
OLLAMA_API_BASE=http://localhost:11434
```

For vLLM or LM Studio:

```ini
FAST_MODEL=openai/your-local-model
EVAL_MODEL=openai/your-local-model
OPENAI_API_BASE=http://localhost:8001/v1
OPENAI_API_KEY=local-dev
```

If local evaluation regularly takes longer than `550ms`, the engine streams immediately with the previous state and applies the score when Ollama finishes. Raise `EVAL_WAIT_MS` only if you want synchronous scoring on slower hardware.

Test both paths with the CLI harness (PowerShell, from `backend/`):

```powershell
.\.venv\Scripts\activate
$env:PYTHONPATH="src"; python -m app.interfaces.cli.harness --adversarial
```

If `EVAL_MODEL` fails three turns in a row, the live transcript prints `[ANALYST DEGRADED — SCORING PAUSED; CHECK EVAL_MODEL]` so misconfigurations surface immediately.

## 4. Local Tunnel & Cloud Setup

- Backend: `uvicorn app.main:app --reload --port 8000` (keep `--workers 1`, because `SessionRegistry`, `UIHub`, and rate limiters live in process memory).
- Frontend: `npm run dev` in `frontend/` proxies `/token`, `/api`, `/twiml`, `/health`, and `/ws` to `http://localhost:8000` (override with `BROKER_BACKEND_URL`).
- Tunnel for Twilio testing: run `ngrok http 8000`, set `PUBLIC_HOST=<bare-ngrok-host>` in `.env`, restart `uvicorn`, and point your TwiML App / phone number webhooks to `https://<bare-ngrok-host>/twiml`.
- Production (Linux / containers): set `ENVIRONMENT=production`, `PUBLIC_HOST`, and `UI_TOKEN_SECRET`, then run `docker compose up --build -d` behind TLS.
