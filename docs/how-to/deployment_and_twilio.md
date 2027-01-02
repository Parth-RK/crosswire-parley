# Deployment & Twilio Production Setup

## 1. Docker & Compose Deployment (Linux / Containers)

The root [`Dockerfile`](../../Dockerfile) builds the React SPA in Stage 1 (Node 20) and installs FastAPI in Stage 2 (Python 3.11-slim), serving both from a single origin on port `8000`.

```powershell
Copy-Item .env.example .env
# Set API keys, Twilio credentials, PUBLIC_HOST, UI_TOKEN_SECRET, and ENVIRONMENT=production
docker compose up --build -d
docker compose ps
```

- [`docker-compose.yml`](../../docker-compose.yml) mounts `broker-data` at `/data` with `SQLITE_PATH=/data/broker.db`, preserving FinOps limits, relationship memory, custom stories, escrow audit rows, and `kill_switch_active`.
- Keep Uvicorn at `--workers 1`. `SessionRegistry`, `UIHub`, and rate limiters store live state in process memory.
- Override `FORWARDED_ALLOW_IPS` (defaults to `127.0.0.1` in `Dockerfile`) to trust your reverse proxy IP when running behind TLS termination.
- `GET /health` returns `status`, `kill_switch`, `active_calls`, `chapters`, `enforce_signatures`, `usage_alert_usd`, `usage_kill_switch_usd`, and `twilio_configured`.
- The container runs Uvicorn with `--proxy-headers --ws-ping-interval 20 --ws-ping-timeout 20`.

## 2. Production Security (`ENVIRONMENT=production`)

```ini
ENVIRONMENT=production
PUBLIC_HOST=your-domain.example.com   # bare hostname[:port], no https://
TWILIO_AUTH_TOKEN=...
UI_TOKEN_SECRET=<strong-random-secret>
```

When `ENVIRONMENT=production`:
- `POST /twiml`, `POST /voice`, `POST /twilio/call-status`, and `POST /twilio/usage-trigger` reject bad or missing `X-Twilio-Signature` headers with HTTP `403`.
- `WS /ws/relay` rejects invalid `x-twilio-signature` handshakes with close code `1008`.
- `WS /ws/ui/{caller_id}` and `POST /api/deal/stage-escrow` require valid HMAC `ui_token` values issued by `GET /token`.
- `PUBLIC_HOST` must match the external hostname Twilio signs against.

## 3. Twilio Console Wiring

1. Phone Number (US PSTN): set A Call Comes In to `POST https://<PUBLIC_HOST>/twiml`. Leave Call Recording, AMD, and Voice Insights Advanced disabled to avoid extra latency and cost.
2. TwiML App (Browser Voice JS SDK): set Voice Request URL to `POST https://<PUBLIC_HOST>/twiml`. Configure `TWILIO_ACCOUNT_SID`, `TWILIO_API_KEY_SID`, `TWILIO_API_KEY_SECRET`, and `TWILIO_TWIML_APP_SID` in `.env` so `GET /token` can issue `VoiceGrant` JWTs.
3. Local testing tunnel: run `ngrok http 8000`, copy the bare ngrok hostname into `PUBLIC_HOST`, and restart `uvicorn`.
4. Usage Triggers (FinOps): point two Twilio Usage Triggers to `POST https://<PUBLIC_HOST>/twilio/usage-trigger`:
   - Soft alert (`USAGE_ALERT_USD`, default `$10.00`) logs a warning.
   - Kill switch (`USAGE_KILL_SWITCH_USD`, default `$18.00`) sets `kill_switch_active = 'true'` in SQLite so `/twiml` returns `<Response><Say>...</Say><Hangup/></Response>` and `POST /api/custom-story` returns `503`.

## 4. Models & Voices

```ini
FAST_MODEL=gemini/gemini-2.5-flash
EVAL_MODEL=gemini/gemini-2.5-flash
DISABLE_THINKING=true
```

- Leave `VOICE_ID_EASY`, `VOICE_ID_MEDIUM`, `VOICE_ID_HARD`, and `VOICE_ID_HELL` blank (or prefixed with `xxxxxxxx-`) so `twiml_builder.py` omits `voice="..."` and Twilio picks a default ElevenLabs voice. Supply valid ElevenLabs v4 library IDs (`VOICE_ID-v4-SPEED_STABILITY_SIMILARITY`) to pin specific voices. Do not embed SSML tags in spoken text, because ElevenLabs v4 reads them literally.
- If using `gemma-4-31b-it`, set `DISABLE_THINKING=false` (Google rejects `thinkingBudget=0` on that model).
- Tune `MAX_DAILY_SECONDS_PER_CALLER`, `MAX_CONCURRENT_CALLS`, `TOKEN_RATE_LIMIT_PER_HOUR`, `STORY_RATE_LIMIT_PER_HOUR`, `PSTN_MAX_DURATION_SEC`, `IDLE_SILENCE_WARN_SEC`, and `IDLE_SILENCE_HANGUP_SEC` in `.env`.
