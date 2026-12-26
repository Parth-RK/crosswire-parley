# Repository Map & Directory Structure

## 1. Complete Directory Tree

```text
crosswire-parley/
├── LICENSE                               # MIT License
├── README.md                             # Project overview, verification guide, Docker quickstart
├── Dockerfile                            # Multi-stage: Node 20 (Vite build) -> Python 3.11-slim (FastAPI)
├── docker-compose.yml                    # Local/prod Compose with persistent /data SQLite volume
├── .dockerignore                         # Keeps Docker build context small and secret-free
├── .env.example                          # Sanitized environment contract
├── .gitignore                            # Ignores .env, *.db*, __pycache__, .venv, node_modules, dist
│
├── chapters/                             # Declarative NPC chapters (drop-in JSON)
│   ├── README.md                         # Quick guide for authoring Chapter 2+
│   └── the_broker.json                   # Chapter 1: The Broker (4 tiers, 15 tactics, 24 artifacts)
│
├── docs/                                 # Project documentation
│   ├── README.md                         # Documentation hub
│   ├── architecture/                     # Technical architecture & repo map
│   │   ├── README.md
│   │   ├── overview.md                   # Clean Architecture boundaries & dual-path design
│   │   ├── repo_map.md                   # This file
│   │   └── runtime_and_data.md           # WS protocol, barge-in, timers, SQLite DDL, endpoints
│   ├── how-to/                           # Guides for players, authors, devs & operators
│   │   ├── README.md
│   │   ├── configuration.md              # Local vs online services, compulsory vs optional matrix
│   │   ├── playing_and_strategy.md       # How to play, tactics & counters, decrypt payoff
│   │   ├── local_development.md          # Setup, Tier-1 pytest, mypy, CLI simulator
│   │   ├── authoring_chapters.md         # ChapterProfile schema & authoring Chapter 2+
│   │   └── deployment_and_twilio.md      # Docker, production sigs, Twilio webhooks, FinOps triggers
│   └── specs/                            # Original locked design specifications
│       ├── 00_chapter_addendum.md
│       ├── 01_twilio_economics.md
│       ├── 02_psych_mechanics.md
│       ├── 03_voice_and_relay_spec.md
│       ├── 04_sdd_architecture.md
│       ├── 05_test_and_hardening.md
│       └── 06_submission_and_demo.md
│
├── backend/
│   ├── pyproject.toml                    # Dependencies, pytest, ruff, mypy config
│   ├── data/                             # Local runtime SQLite directory (.gitkeep)
│   ├── static/                           # Compiled SPA mount target inside container (.gitkeep)
│   │
│   ├── src/
│   │   └── app/
│   │       ├── __init__.py
│   │       ├── main.py                   # FastAPI entrypoint + lifespan + SPA static mount
│   │       │
│   │       ├── bootstrap/                # Composition Root & typed settings
│   │       │   ├── __init__.py
│   │       │   ├── config.py             # Pydantic Settings (.env -> FinOps/QA/LLM/Twilio config)
│   │       │   └── container.py          # AppContainer.create(): single wiring point
│   │       │
│   │       ├── domain/                   # PURE CORE (Zero framework / IO / vendor imports)
│   │       │   ├── __init__.py
│   │       │   ├── models/
│   │       │   │   ├── __init__.py
│   │       │   │   ├── chapter.py        # ChapterProfile, DifficultyConfig, TacticPattern, PersonaConfig
│   │       │   │   ├── state.py          # StateVector, CallStatus, TacticID, ReturningCallerContext, UIEvent
│   │       │   │   ├── evaluation.py     # EvaluatorOutput, CallerIntent, CallerTone
│   │       │   │   └── dossier.py        # VerificationResult, PsychologicalDossier
│   │       │   └── services/
│   │       │       ├── __init__.py
│   │       │       ├── psych_engine.py   # Pure Voss/Kirschner/Cialdini math, tactic tree, tick()
│   │       │       ├── sanitizer.py      # StreamingSanitizer + TTS regex rules + 28-word clause cap
│   │       │       └── verifier.py       # normalize_intel, rapidfuzz (>=85%), pick_artifact, build_dossier
│   │       │
│   │       ├── application/              # USE CASES & PORTS (Orchestration, Protocol-only)
│   │       │   ├── __init__.py
│   │       │   ├── ports/
│   │       │   │   ├── __init__.py
│   │       │   │   ├── llm.py            # LLMGateway Protocol
│   │       │   │   ├── repositories.py   # FinOpsRepo, MemoryRepo, SessionRepo, FlagRepo + CallSessionRecord
│   │       │   │   ├── chapters.py       # ChapterCatalog Protocol + ChapterNotFoundError
│   │       │   │   └── transport.py      # RelaySink, UIEventBus Protocols
│   │       │   ├── prompts/
│   │       │   │   ├── __init__.py
│   │       │   │   ├── fast_prompt.py    # <600-token Fast Path prompt hydrated from ChapterProfile
│   │       │   │   └── eval_prompt.py    # Compact Slow Path JSON classifier prompt
│   │       │   └── services/
│   │       │       ├── __init__.py
│   │       │       ├── call_session.py   # CallSession, TurnContext, SessionRegistry
│   │       │       ├── turn_orchestrator.py  # Dual-path Fast/Slow runner + stale-turn guard
│   │       │       ├── barge_in.py       # Deterministic 5-step interrupt & history truncation
│   │       │       ├── timers.py         # AuctionTimer preemption + IdleSilenceWatcher
│   │       │       ├── finops_guard.py   # Kill-switch, concurrent cap, per-caller 600s/day check
│   │       │       └── verify_artifact.py    # VerifyArtifactService (fuzzy match + DB update + Dossier)
│   │       │
│   │       ├── infrastructure/           # CONCRETE ADAPTERS (Vendors, DB, Filesystem)
│   │       │   ├── __init__.py
│   │       │   ├── chapters/
│   │       │   │   ├── __init__.py
│   │       │   │   └── json_catalog.py   # JsonChapterCatalog loading chapters/*.json
│   │       │   ├── llm/
│   │       │   │   ├── __init__.py
│   │       │   │   └── litellm_gateway.py    # LiteLLMGateway (stream_reply + safe JSON evaluate_turn)
│   │       │   ├── persistence/
│   │       │   │   ├── __init__.py
│   │       │   │   └── sqlite/
│   │       │   │       ├── __init__.py
│   │       │   │       ├── database.py   # Database (aiosqlite WAL, busy_timeout, migrations)
│   │       │   │       ├── schema.sql    # caller_finops, caller_chapter_memory, call_sessions, system_flags
│   │       │   │       └── repositories.py   # SQLiteFinOpsRepo, SQLiteMemoryRepo, SQLiteSessionRepo, SQLiteFlagRepo
│   │       │   ├── twilio/
│   │       │   │   ├── __init__.py
│   │       │   │   ├── security.py       # X-Twilio-Signature validator (HTTP + WS candidates)
│   │       │   │   ├── twiml_builder.py  # Chapter-driven <ConversationRelay> XML generator
│   │       │   │   ├── token_issuer.py   # TwilioTokenIssuer (AccessToken + VoiceGrant)
│   │       │   │   └── relay_schemas.py  # Inbound/outbound WS frames + WebSocketRelaySink
│   │       │   └── telemetry/
│   │       │       ├── __init__.py
│   │       │       ├── latency.py        # LatencyTelemetry structured JSON logger
│   │       │       └── rate_limiter.py   # SlidingWindowRateLimiter (GET /token per-IP)
│   │       │
│   │       └── interfaces/               # DELIVERY LAYER (Thin controllers)
│   │           ├── __init__.py
│   │           ├── http/
│   │           │   ├── __init__.py
│   │           │   ├── dependencies.py   # FastAPI Depends() accessors + require_twilio_signature
│   │           │   ├── health.py         # GET /health
│   │           │   ├── chapters.py       # GET /api/chapters
│   │           │   ├── token.py          # GET /token
│   │           │   ├── twiml.py          # POST /twiml, POST /voice, POST /twilio/call-status
│   │           │   ├── finops.py         # POST /twilio/usage-trigger
│   │           │   └── verify.py         # POST /api/verify-intel
│   │           ├── ws/
│   │           │   ├── __init__.py
│   │           │   ├── relay_ws.py       # WS /ws/relay
│   │           │   ├── ui_ws.py          # WS /ws/ui/{caller_id}
│   │           │   └── ui_bus.py         # UIHub in-memory pub/sub
│   │           └── cli/
│   │               ├── __init__.py
│   │               ├── harness.py        # Interactive CLI simulator + TerminalRelaySink
│   │               └── adversarial.py    # 5 automated red-team caller scripts + OfflineLLMGateway
│   │
│   └── tests/                            # Mirrors source layers (Tier 1 = fully offline, no live Twilio/LLM)
│       ├── __init__.py
│       ├── conftest.py                   # Shared fixtures: broker_profile, in-memory fakes, sqlite_db
│       ├── unit/
│       │   ├── domain/
│       │   │   ├── test_psych_engine.py  # Boundary AST check + math, traps, tactic tree, terminal states
│       │   │   ├── test_sanitizer.py     # Regex pipeline + streaming bracket hold + 28-word cap
│       │   │   └── test_verifier.py      # Artifact pool, number_to_words, rapidfuzz >= 85%, dossier
│       │   └── application/
│       │       ├── test_barge_in.py      # Mid-stream interrupt & empty-utterance history removal
│       │       ├── test_orchestrator.py  # Stale-turn guard, uninterruptible terminals, prompt hydration
│       │       ├── test_timers.py        # AuctionTimer expiration + IdleSilenceWatcher warn/hangup
│       │       └── test_finops_guard.py  # Kill-switch, cross-chapter 600s cap, concurrent call cap
│       └── integration/
│           ├── test_sqlite_repos.py      # WAL mode, UTC reset, chapter isolation, kill-switch persistence, LiteLLM
│           ├── test_http_routes.py       # /health, /api/chapters, /twiml, /token, /twilio/*, /api/verify-intel, 403 sigs
│           └── test_relay_ws.py          # Mock ConversationRelay WS roundtrip, UIHub push, WS 1008 sig rejection
│
└── frontend/                             # React + Vite + TypeScript + Tailwind SPA
    ├── index.html
    ├── package.json
    ├── package-lock.json
    ├── postcss.config.js
    ├── tailwind.config.js
    ├── tsconfig.json
    ├── vite.config.ts                    # Dev proxy (/api, /token, /twiml, /health, /ws -> :8000)
    ├── public/
    │   └── favicon.svg
    └── src/
        ├── main.tsx
        ├── App.tsx                       # Split-screen layout (Dialer | Psych HUD | Decrypt Terminal)
        ├── index.css
        ├── vite-env.d.ts
        ├── types/
        │   └── broker.ts                 # Shared TS interfaces matching backend JSON contracts
        ├── services/
        │   ├── api.ts                    # Typed fetch wrappers (/api/chapters, /token, /api/verify-intel)
        │   └── format.ts                 # formatDuration, clamp01, percent, titleCase
        ├── hooks/
        │   ├── useChapters.ts            # Loads chapter & difficulty metadata from /api/chapters
        │   ├── useCallerId.ts            # Persistent browser session UUID in localStorage
        │   ├── useTwilioVoice.ts         # @twilio/voice-sdk Device lifecycle, mute, DTMF, hangup
        │   └── useBrokerSocket.ts        # Reconnecting WS /ws/ui/{caller_id} state stream
        └── components/
            ├── layout/
            │   └── HeaderBar.tsx         # Chapter switcher badge, Voice SDK & WS status indicators
            ├── dialer/
            │   ├── DifficultySelector.tsx # EASY–HELL cards with timer & accent metadata
            │   ├── CallControls.tsx      # Dial / Hangup / Mute / Turn & Lies counters / DTMF (*, #)
            │   └── AuctionTimer.tsx      # Synced SVG countdown ring + <60s critical alert pulse
            ├── telemetry/
            │   ├── PsychMeters.tsx       # Live Compliance, Suspicion, Patience, Leverage Exposed bars
            │   ├── TacticBadge.tsx       # Active Voss/Kirschner/Cialdini tactic highlight
            │   └── MemoryFlagsList.tsx   # Live extracted caller claims & contradiction badge
            └── payoff/
                ├── DecryptTerminal.tsx   # CRT terminal input for post-win artifact verification
                └── DossierModal.tsx      # Green-flash "INTEL VERIFIED" + Psychological Dossier Card
```

---

## 2. Responsibility Quick Reference

| Concern | Single Source of Truth |
| :--- | :--- |
| Environment & thresholds | `backend/src/app/bootstrap/config.py` (`Settings`) |
| Dependency wiring | `backend/src/app/bootstrap/container.py` (`AppContainer`) |
| Chapter definitions | `chapters/*.json` validated into `ChapterProfile` |
| State math & tactic tree | `backend/src/app/domain/services/psych_engine.py` |
| TTS output sanitization | `backend/src/app/domain/services/sanitizer.py` (`StreamingSanitizer`) |
| Artifact normalization & dossier | `backend/src/app/domain/services/verifier.py` |
| Dual-path turn lifecycle | `backend/src/app/application/services/turn_orchestrator.py` |
| SQLite schema & migrations | `backend/src/app/infrastructure/persistence/sqlite/schema.sql` & `database.py` |
| Twilio WS protocol validation | `backend/src/app/infrastructure/twilio/relay_schemas.py` |
