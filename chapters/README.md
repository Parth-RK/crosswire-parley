# Authoring New Chapters

Every playable NPC encounter in this engine is defined declaratively as a JSON file in `/chapters/*.json` and validated at startup against `ChapterProfile` (`backend/src/app/domain/models/chapter.py`).

Adding **Chapter 2+** requires **zero changes** to the domain math, orchestrator, Twilio adapter, or React UI.

## Quick Start

1. Copy `chapters/the_broker.json` to `chapters/<your_chapter_id>.json` (e.g., `chapters/the_archivist.json`).
2. Update `chapter_id` to match your slug (`^[a-z0-9_]+$`), along with `title`, `subtitle`, `tagline`, and `npc_codename`.
3. Customize `persona`:
   - `system_premise`: Core character framing for the `<600`-token Fast Path prompt.
   - `release_prefix` / `release_suffix`: Spoken wrapper around the verbatim artifact on `WON`.
   - `terminal_lines` and `returning_hooks`: In-character lines keyed by `CallStatus`.
   - `dtmf_reactions`: Responses for `digit`, `star` (`*`), and `pound` (`#`).
4. Tune the four `difficulties` (`EASY`, `MEDIUM`, `HARD`, `HELL`):
   - `time_limit_sec`, `win_threshold`, starting `compliance` / `suspicion` / `patience`, `compliance_multiplier`, `suspicion_multiplier`, `patience_decay`, `accent`, and `opening_line`.
5. Tailor all 15 `tactics` (`prompt_instruction` + `<25`-word `fallback_line` + UI metadata).
6. Supply at least **20** unique spoken-English win strings in `artifacts`.
7. Restart the backend (or re-run the CLI harness with `--chapter <your_chapter_id>`).

## Rules Enforced by Validation

- All 4 difficulty tiers (`EASY`, `MEDIUM`, `HARD`, `HELL`) must be present.
- All 15 `TacticID` entries (12 active tactics + 3 terminal tactics) must be defined.
- `artifacts` must contain at least 20 non-empty unique strings.
- `fallback_line` values should remain under 25 words without markdown or stage directions (`*sighs*`, `[laughs]`) so TTS output stays clean.
- Caller memory in SQLite is isolated by `(caller_id, chapter_id)`, while FinOps daily usage (`600s/day`) is enforced globally across all chapters per `caller_id`.
