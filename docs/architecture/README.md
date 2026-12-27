# Architecture Documentation

Technical documentation for the Clean Architecture (Hexagonal / Ports & Adapters) design in `crosswire-parley`.

- **[Architecture Overview](overview.md)** — Inward-only dependency boundaries, Composition Root (`AppContainer`), bounded perceive-then-speak pipeline, Chapter vs. Story separation, and Companion SPA layout.
- **[Repository Map & Directory Structure](repo_map.md)** — Annotated directory tree and single-source-of-truth responsibility table.
- **[Runtime Flows & Data Model](runtime_and_data.md)** — HTTP/WS contracts, escrow settlement and two-pillar win gate, barge-in recovery, timers, and SQLite WAL v5 schema (7 tables).
