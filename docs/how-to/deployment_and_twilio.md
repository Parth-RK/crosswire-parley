# Deployment & Twilio Production Setup

---

## 1. Docker & Compose Deployment

The root [`Dockerfile`](../../Dockerfile) builds the React SPA in Stage 1 (Node 20) and installs the FastAPI backend in Stage 2 (Python 3.11-slim), serving both from a single origin on port `8000`.

```bash
cp .env.example .env
# Populate real API keys, Twilio credentials, PUBLIC_HOST, and ENVIRONMENT=production
docker compose up --build -d
docker compose ps
```

- **Persistent State:** [`docker-compose.yml`](../../docker-compose.yml) mounts the `broker-data` volume at `/data` and sets `SQLITE_PATH=/data/broker.db`, preserving `caller_finops`, `caller_chapter_memory`, `call_sessions`, and the `$18` `kill_switch_active` flag across container restarts.
- **Healthcheck:** `GET /health` returns `{"status": "ok", "kill_switch": false, "active_calls": 0, "chapters": ["the_broker"]}`.
- **WebSocket Keepalive:** The container starts Uvicorn with `--ws-ping-interval 20 --ws-ping-timeout 20`.

---

## 2. Production Security (`ENVIRONMENT=production`)

Set these variables in `.env` before exposing the service publicly:

```ini
ENVIRONMENT=production
PUBLIC_HOST=your-domain.example.com   # Hostname[:port] without https://
TWILIO_AUTH_TOKEN=...
```

When `ENVIRONMENT=production`:
- HTTP `POST /twiml`, `POST /voice`, `POST /twilio/call-status`, and `POST /twilio/usage-trigger` reject invalid or missing `X-Twilio-Signature` headers with **HTTP `403`**.
- WebSocket `/ws/relay` rejects invalid or missing `x-twilio-signature` handshakes with **close code `1008`**.
- Note: `PUBLIC_HOST` must match the external hostname Twilio signs against (used to construct `https://{PUBLIC_HOST}/...` and `wss://{PUBLIC_HOST}/ws/relay`).

---

## 3. Twilio Console Wiring

1. **Phone Number (US Inbound PSTN):**
   - Configure **A Call Comes In** webhook → `POST https://<PUBLIC_HOST>/twiml`.
   - Disable Call Recording, AMD, and Voice Insights Advanced to stay within the `$0.0785/min` rate.
2. **TwiML App (Browser Voice JS SDK):**
   - Create a TwiML App with **Voice Request URL** → `POST https://<PUBLIC_HOST>/twiml`.
   - Set `TWILIO_ACCOUNT_SID`, `TWILIO_API_KEY_SID`, `TWILIO_API_KEY_SECRET`, and `TWILIO_TWIML_APP_SID` in `.env` so `GET /token` can mint `VoiceGrant` JWTs.
3. **FinOps Usage Triggers (`$10` Alert / `$18` Kill Switch):**
   - Create two Twilio Usage Triggers watching total account usage (`AllTime` or current billing cycle) pointing to `POST https://<PUBLIC_HOST>/twilio/usage-trigger`:
     - Soft alert trigger at `$10.00` (`USAGE_ALERT_USD=10.00`) — logs `WARNING`.
     - Hard kill switch at `$18.00` (`USAGE_KILL_SWITCH_USD=18.00`) — sets `kill_switch_active = 'true'` in SQLite so all subsequent `/twiml` calls return `<Say>Line burned...</Say><Hangup/>`.

---

## 4. Swapping LLM Providers & ElevenLabs Voices

All models and voices are environment-configurable without code edits:

- **Fast & Slow Models (LiteLLM):**
  ```ini
  FAST_MODEL=gemini/gemini-2.5-flash     # Or openai/gpt-4.1-mini, anthropic/claude-3-5-haiku, ollama/...
  EVAL_MODEL=gemini/gemini-2.5-flash
  ```
- **ElevenLabs v4 Voices (`VOICE_ID-v4-SPEED_STABILITY_SIMILARITY`):**
  ```ini
  VOICE_ID_EASY=<id>-v4-1.02_0.55_0.75
  VOICE_ID_MEDIUM=<id>-v4-1.08_0.45_0.80
  VOICE_ID_HARD=<id>-v4-0.95_0.75_0.85
  VOICE_ID_HELL=<id>-v4-1.12_0.35_0.80
  ```
  - Note: Do **not** embed SSML tags (`<break>`, `<prosody>`)—ElevenLabs v4 speaks them literally.
- **Guardrail Thresholds:** Tune `MAX_DAILY_SECONDS_PER_CALLER`, `MAX_CONCURRENT_CALLS`, `TOKEN_RATE_LIMIT_PER_HOUR`, `PSTN_MAX_DURATION_SEC`, `IDLE_SILENCE_WARN_SEC`, and `IDLE_SILENCE_HANGUP_SEC` directly in `.env`.
