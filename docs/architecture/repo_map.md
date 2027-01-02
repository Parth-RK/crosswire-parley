# Repository Map & Directory Structure

## 1. Directory Tree

```text
crosswire-parley/
├── LICENSE                               # MIT License
├── README.md                             # Overview, quick verification, local & Docker runbook
├── start.ps1                             # Windows bootstrap & dual-server launcher
├── Dockerfile                            # Multi-stage: Node 20 (Vite build) -> Python 3.11-slim (FastAPI)
├── docker-compose.yml                    # Compose stack with persistent /data SQLite volume
├── .dockerignore                         # Keeps Docker build context small and secret-free
├── .env.example                          # Sanitized environment contract
├── .gitignore                            # Ignores .env, *.db*, __pycache__, .venv, node_modules, dist
│
├── chapters/                             # Declarative NPC chapters (drop-in JSON)
│   ├── README.md                         # Quick checklist for authoring Chapter 2+
│   └── the_broker.json                   # Chapter 1: The Broker (v1.5, 2 preset stories, 4 tiers, 15 tactics)
│
├── docs/
│   ├── README.md                         # Documentation hub
│   ├── architecture/                     # Architecture & runtime docs
│   │   ├── README.md
│   │   ├── overview.md                   # Hexagonal boundaries, dual-path pipeline, StoryPack
│   │   ├── repo_map.md                   # Directory tree and responsibility reference
│   │   ├── runtime_and_data.md           # Endpoints, turn/escrow lifecycle, SQLite v5 schema
│   │   ├── design-svg.py                 # Matplotlib script generating crosswire-parley-architecture.png
│   │   └── crosswire-parley-architecture.png
│   ├── how-to/                           # Task-oriented guides
│   │   ├── README.md
│   │   ├── configuration.md              # Local (Ollama) vs. cloud config matrix
│   │   ├── playing_and_strategy.md       # Moves, Deal Desk, relationship stages, escrow, decrypt payoff
│   │   ├── local_development.md          # Setup, Tier-1 tests, mypy/ruff, vitest, CLI harness
│   │   ├── authoring_chapters.md         # ChapterProfile & StoryPack v1.5 schema reference
│   │   └── deployment_and_twilio.md      # Docker, single-worker WAL, Twilio webhooks, FinOps triggers
│   └── specs/                            # Method and contract specs (chapter-agnostic)
│       ├── 00_chapter_addendum.md
│       ├── 01_twilio_economics.md
│       ├── 02_psych_mechanics.md
│       ├── 03_voice_and_relay_spec.md
│       ├── 04_sdd_architecture.md
│       └── 05_test_and_hardening.md
│
├── backend/
│   ├── pyproject.toml                    # Dependencies, pytest, ruff, mypy config
│   ├── data/                             # Local runtime SQLite directory (.gitkeep)
│   ├── static/                           # Compiled SPA mount target inside container (.gitkeep)
│   ├── src/app/
│   │   ├── main.py                       # FastAPI entrypoint + lifespan + SPA static mount
│   │   ├── bootstrap/
│   │   │   ├── config.py                 # Pydantic Settings (.env -> server/LLM/Twilio/FinOps config)
│   │   │   └── container.py              # AppContainer.create(): single composition root
│   │   ├── domain/                       # Pure core (zero framework / IO / vendor imports)
│   │   │   ├── models/
│   │   │   │   ├── chapter.py            # ChapterProfile, StoryPack, StoryBrief, StoryEconomics, IntelLead
│   │   │   │   ├── state.py              # StateVector, RelationshipStage, MemoryEntry, UIEvent, deal state
│   │   │   │   ├── evaluation.py         # EvaluatorOutput, MoveType, ConflictKind, OfferExtraction
│   │   │   │   └── dossier.py            # VerificationResult, PsychologicalDossier (incl. Deal Grade)
│   │   │   └── services/
│   │   │       ├── psych_engine.py       # Graded deltas, typed memory, utility tactic selector, deal rules
│   │   │       ├── economics.py          # VOI pricing, ZOPA derivation, FX parsing, escrow PIN, Deal Grade
│   │   │       ├── identity.py           # Name sanitization, fuzzy match, trust stages, recency buckets
│   │   │       ├── story_validator.py    # Pure validator for generated StoryPacks & stakes_tier clamp
│   │   │       ├── sanitizer.py          # StreamingSanitizer, 28-word cap, contraction banned-phrase check
│   │   │       └── verifier.py           # normalize_intel, rapidfuzz (>=85%), pick_lead, build_dossier
│   │   ├── application/                  # Use cases & ports (Protocol-only, zero vendor imports)
│   │   │   ├── ports/
│   │   │   │   ├── llm.py                # LLMGateway & StoryGenerator Protocols
│   │   │   │   ├── repositories.py       # FinOps, Memory, Relationship, Session, Flag, CustomStory, Deal repos
│   │   │   │   ├── chapters.py           # ChapterCatalog Protocol + ChapterNotFoundError
│   │   │   │   └── transport.py          # RelaySink, UIEventBus Protocols
│   │   │   ├── prompts/
│   │   │   │   ├── fast_prompt.py        # <650-token Fast Path prompt (DEAL + RELATIONSHIP + private read)
│   │   │   │   ├── eval_prompt.py        # Slow analyst JSON prompt (moves, facts/terms, offers, identity)
│   │   │   │   └── story_gen_prompt.py   # Custom StoryPack JSON prompt (stakes_tier enum only)
│   │   │   └── services/
│   │   │       ├── call_session.py       # CallSession, TurnContext, SessionRegistry
│   │   │       ├── turn_orchestrator.py  # Bounded perceive-then-speak, escrow PIN, DTMF #PIN#, lifecycle
│   │   │       ├── story_resolver.py     # StoryResolver, GenerateStoryService, public serializer
│   │   │       ├── barge_in.py           # 5-step interrupt & history truncation
│   │   │       ├── timers.py             # AuctionTimer + IdleSilenceWatcher
│   │   │       ├── finops_guard.py       # Kill-switch, concurrent cap, cross-chapter 600s/day check
│   │   │       └── verify_artifact.py    # Fuzzy verification + atomic trust bonus + Dossier builder
│   │   ├── infrastructure/               # Concrete adapters
│   │   │   ├── chapters/
│   │   │   │   └── json_catalog.py       # JsonChapterCatalog loading chapters/*.json
│   │   │   ├── llm/
│   │   │   │   └── litellm_gateway.py    # LiteLLMGateway (stream_reply, evaluate_turn, generate_story)
│   │   │   ├── persistence/sqlite/
│   │   │   │   ├── database.py           # aiosqlite WAL wrapper & v1–v3 -> v5 additive migration runner
│   │   │   │   ├── schema.sql            # 7 tables incl. caller_relationships, custom_stories, deal_settlements
│   │   │   │   └── repositories.py       # SQLite implementations of all repository ports
│   │   │   ├── twilio/
│   │   │   │   ├── security.py           # X-Twilio-Signature validator (HTTP + WS candidates)
│   │   │   │   ├── twiml_builder.py      # Chapter/story-driven <ConversationRelay> XML generator
│   │   │   │   ├── token_issuer.py       # TwilioTokenIssuer (AccessToken + VoiceGrant)
│   │   │   │   └── relay_schemas.py      # Inbound/outbound WS frames + WebSocketRelaySink
│   │   │   └── telemetry/
│   │   │       ├── latency.py            # LatencyTelemetry structured JSON logger
│   │   │       ├── rate_limiter.py       # SlidingWindowRateLimiter (token, custom story, rotate)
│   │   │       └── ui_token.py           # HMAC UITokenSigner for /ws/ui and /api/deal/stage-escrow
│   │   └── interfaces/                   # Thin delivery layer
│   │       ├── http/
│   │       │   ├── dependencies.py       # FastAPI Depends() accessors + require_twilio_signature
│   │       │   ├── health.py             # GET /health
│   │       │   ├── chapters.py           # GET /api/chapters
│   │       │   ├── caller_memory.py      # GET /api/caller-memory, POST /api/caller-identity/rotate
│   │       │   ├── custom_story.py       # POST /api/custom-story
│   │       │   ├── deal.py               # POST /api/deal/stage-escrow
│   │       │   ├── token.py              # GET /token
│   │       │   ├── twiml.py              # POST /twiml, POST /voice, POST /twilio/call-status
│   │       │   ├── finops.py             # POST /twilio/usage-trigger
│   │       │   └── verify.py             # GET /api/session-status, POST /api/verify-intel
│   │       ├── ws/
│   │       │   ├── relay_ws.py           # WS /ws/relay
│   │       │   ├── ui_ws.py              # WS /ws/ui/{caller_id}
│   │       │   └── ui_bus.py             # UIHub in-memory pub/sub
│   │       └── cli/
│   │           ├── harness.py            # Interactive CLI simulator + TerminalRelaySink
│   │           └── adversarial.py        # 8 automated red-team caller scenarios (A–H) + OfflineLLMGateway
│   └── tests/                            # Offline Tier-1 suite (14 test files)
│       ├── conftest.py
│       ├── unit/domain/
│       │   ├── test_psych_engine.py      # AST purity (domain/ + application/) + math, memory, tactics, terminals
│       │   ├── test_economics.py         # VOI tables, FX parsing, bluff lock, two-pillar gate, prompt budget
│       │   ├── test_identity.py          # Name sanitizer, trust deltas, offsets, recency, prompt throttle
│       │   ├── test_story_validator.py   # Prompt-seed & generated StoryPack safety checks
│       │   ├── test_sanitizer.py         # Regex pipeline, bracket hold, 28-word cap
│       │   └── test_verifier.py          # Lead pool, number_to_words, rapidfuzz >=85%, dossier
│       ├── unit/application/
│       │   ├── test_barge_in.py
│       │   ├── test_orchestrator.py
│       │   ├── test_timers.py
│       │   └── test_finops_guard.py
│       └── integration/
│           ├── test_sqlite_repos.py      # WAL, UTC reset, scoping, atomic bonus, v3->v4 migration
│           ├── test_http_routes.py       # All HTTP routes, sig gates, custom story & memory isolation
│           ├── test_deal_escrow.py       # Escrow auth, budget cap, shortfall PIN mask, idempotency
│           └── test_relay_ws.py          # Relay WS roundtrip, UI token 1008 rejection, UIHub push
│
└── frontend/                             # React 18 + Vite 5 + TypeScript + Tailwind 3 SPA
    ├── index.html                        # Loads JetBrains Mono & Bebas Neue
    ├── package.json                      # typecheck, test (vitest), build
    ├── package-lock.json
    ├── postcss.config.js
    ├── tailwind.config.js
    ├── tsconfig.json
    ├── vite.config.ts                    # Dev proxy -> :8000 (BROKER_BACKEND_URL override)
    ├── vitest.config.ts                  # jsdom test config (7 test files, 27 tests)
    ├── public/
    │   └── favicon.svg
    └── src/
        ├── App.tsx                       # Split-screen layout, story tabs, live transcript, escrow wiring
        ├── index.css
        ├── main.tsx
        ├── vite-env.d.ts
        ├── types/broker.ts               # Shared TS contracts matching backend schemas
        ├── services/{api.ts, format.ts}
        ├── test/setup.ts                 # Vitest DOM setup
        ├── hooks/
        │   ├── useChapters.ts            # Loads /api/chapters (explicit error/retry banner)
        │   ├── useHealth.ts              # Polls /health every 30s for live security/FinOps badges
        │   ├── useCallerId.ts            # Persistent localStorage ID + identity rotation
        │   ├── useTwilioVoice.ts         # @twilio/voice-sdk lifecycle + story_id forwarding
        │   ├── useBrokerSocket.ts        # Standby-safe authenticated WS /ws/ui/{caller_id}
        │   └── useBrokerSocket.test.ts
        └── components/
            ├── layout/
            │   ├── ErrorBoundary.tsx
            │   └── HeaderBar.tsx
            ├── dialer/
            │   ├── DifficultySelector.tsx
            │   ├── CallControls.tsx      # Dial, hangup, mute, toggleable 0–9/*/# DTMF keypad
            │   ├── AuctionTimer.tsx      # Accessible SVG countdown + live warnings
            │   ├── AuctionTimer.test.tsx
            │   ├── IdentityMemoryPanel.tsx # Trust bar, identity rotation toast & confirmation
            │   └── IdentityMemoryPanel.test.tsx
            ├── telemetry/
            │   ├── PsychMeters.tsx       # Progressbar ARIA + pre-call starting stats
            │   ├── DealDeskStrip.tsx     # Budget, ask, rival band, offer, Stage Escrow & PIN banner
            │   ├── DealDeskStrip.test.tsx
            │   ├── TacticBadge.tsx
            │   └── MemoryFlagsList.tsx
            └── payoff/
                ├── DecryptTerminal.tsx   # Reload-safe fuzzy decrypt terminal
                ├── DecryptTerminal.test.tsx
                ├── DossierModal.tsx      # Focus-trapped modal with epilogue, trust delta & Deal Grade
                ├── DossierModal.test.tsx
                ├── PostLossDebrief.tsx   # Actionable debrief on loss states
                └── PostLossDebrief.test.tsx
```

## 2. Responsibility Quick Reference

| Concern | Single Source of Truth |
| :--- | :--- |
| Environment & thresholds | `backend/src/app/bootstrap/config.py` (`Settings`) |
| Dependency wiring | `backend/src/app/bootstrap/container.py` (`AppContainer`) |
| Chapter & story definitions | `chapters/*.json` (`ChapterProfile` / `StoryPack`) |
| State math & tactic selection | `backend/src/app/domain/services/psych_engine.py` |
| VOI pricing, FX & escrow PIN | `backend/src/app/domain/services/economics.py` |
| Relationship & name rules | `backend/src/app/domain/services/identity.py` |
| Custom plot safety validation | `backend/src/app/domain/services/story_validator.py` |
| TTS sanitization & banned phrases | `backend/src/app/domain/services/sanitizer.py` |
| Artifact matching & dossier | `backend/src/app/domain/services/verifier.py` |
| Dual-path turn & escrow flow | `backend/src/app/application/services/turn_orchestrator.py` |
| SQLite schema & migrations | `backend/src/app/infrastructure/persistence/sqlite/schema.sql` & `database.py` |
| Twilio WS protocol validation | `backend/src/app/infrastructure/twilio/relay_schemas.py` |
