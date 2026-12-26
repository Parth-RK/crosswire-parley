# How-To Guides

Practical, zero-fluff guides for players, chapter designers, developers, and operators.

- **[Configuring Local & Online Services](configuration.md)** — Complete breakdown of compulsory vs optional configuration across Ollama/local LLMs, offline mode, Browser SDK, PSTN, and production deployments.
- **[Playing & Negotiation Strategy](playing_and_strategy.md)** — How the psychological state machine scores your utterances, how each Voss/Kirschner/Cialdini tactic triggers and how to counter it, difficulty tiers, DTMF probes, and post-win decryption.
- **[Local Development & Testing](local_development.md)** — Setting up the Python/React dev environment, running the offline interactive & adversarial CLI simulator, and executing Tier-1 `pytest`, `mypy`, `ruff`, and Vite builds.
- **[Authoring Chapters (Chapter 2+)](authoring_chapters.md)** — Dropping a new JSON chapter into `chapters/` with zero code edits, complete `ChapterProfile` schema reference, and TTS/prosody guidelines.
- **[Deployment & Twilio Wiring](deployment_and_twilio.md)** — Multi-stage Docker & Compose deployment, production `X-Twilio-Signature` enforcement, TwiML App & PSTN webhook configuration, Usage Trigger circuit-breakers, and LiteLLM model hot-swapping.
