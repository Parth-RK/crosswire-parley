# Documentation Hub

Documentation for **Crosswire Parley**, a chapter-driven voice negotiation engine. The included reference chapter is **Chapter 1: *The Broker*** (`chapters/the_broker.json`, `v1.5`).

## Sections

| Section | Audience | Contents |
| :--- | :--- | :--- |
| **[Architecture](architecture/README.md)** | Engineers & Reviewers | Hexagonal boundaries, bounded perceive-then-speak loop, `StoryPack`, VOI deal ledger, SQLite v5 schema, and repository map. |
| **[How-To Guides](how-to/README.md)** | Players, Authors & Operators | Local (Ollama) & cloud configuration, playing & escrow strategy, local dev & tests, authoring Chapter 2+ JSON files, and Docker/Twilio setup. |
| **[Design Specs](specs/)** | Historical Reference | Original v1.0 baseline specs (`00` addendum through `06` submission script). Kept frozen; see `architecture/` and `how-to/` for current behavior. |

## Quick Links

- **Configure Local & Online Services:** [`docs/how-to/configuration.md`](how-to/configuration.md)
- **Play, Negotiate & Escrow Strategy:** [`docs/how-to/playing_and_strategy.md`](how-to/playing_and_strategy.md)
- **Author a New Chapter (`chapters/*.json`):** [`docs/how-to/authoring_chapters.md`](how-to/authoring_chapters.md)
- **Local Development & Tier-1 Tests:** [`docs/how-to/local_development.md`](how-to/local_development.md)
- **Docker & Twilio Production Setup:** [`docs/how-to/deployment_and_twilio.md`](how-to/deployment_and_twilio.md)
- **Repository Map:** [`docs/architecture/repo_map.md`](architecture/repo_map.md)
