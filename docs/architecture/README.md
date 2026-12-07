# Architecture Documentation

Detailed technical documentation for the Voice NPC Engine's Clean Architecture (Hexagonal / Ports & Adapters) design.

- **[Architecture Overview](overview.md)** — Inward-only dependency boundaries, Composition Root (`AppContainer`), dual-path Fast/Slow LLM pipeline, FinOps/security boundaries, and frontend structure.
- **[Repository Map & Directory Structure](repo_map.md)** — Complete annotated directory tree and layer-by-layer file responsibilities.
- **[Runtime Flows & Data Model](runtime_and_data.md)** — ConversationRelay WebSocket lifecycle, 5-step barge-in recovery, `AuctionTimer` & `IdleSilenceWatcher`, SQLite WAL schema, and HTTP/WS interface contracts.
