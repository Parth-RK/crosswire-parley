# Architecture Documentation

Technical documentation for the hexagonal (ports and adapters) architecture in `crosswire-parley`.

- [Architecture Overview](overview.md): inward-only dependency boundaries, composition root (`AppContainer`), bounded perceive-then-speak pipeline, chapter vs. story separation, and companion SPA layout.
- [Repository Map & Directory Structure](repo_map.md): directory tree and single-source-of-truth responsibility table.
- [Runtime Flows & Data Model](runtime_and_data.md): HTTP/WS contracts, escrow settlement and two-pillar win gate, barge-in recovery, timers, and SQLite WAL v5 schema (7 tables).
