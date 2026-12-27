# Authoring New Chapters

Every playable encounter is a JSON file in `chapters/*.json`, validated at startup into `ChapterProfile` (`backend/src/app/domain/models/chapter.py`). Adding Chapter 2+ requires zero Python or TypeScript changes.

See the full schema and walkthrough in [`docs/how-to/authoring_chapters.md`](../docs/how-to/authoring_chapters.md).

## Quick Checklist

1. Copy `chapters/the_broker.json` to `chapters/<your_slug>.json` and update `chapter_id`, `title`, `subtitle`, `tagline`, and `npc_codename`.
2. Keep `persona` (voice traits, contraction-checked `banned_phrases`, `social_rules`, `dtmf_reactions`, `callback_hooks`, `deal_refusal_hints`, neutral `terminal_lines`) plot-agnostic.
3. Tune all 4 `difficulties` (`EASY`, `MEDIUM`, `HARD`, `HELL`) and all 15 `tactics` (`12` active + `3` terminal). Keep `fallback_line` under 25 words with no markdown or stage directions.
4. Put 1–2 preset plots under `stories` (`StoryPack`), each with a `brief` (`npc_context` and `domain_scope` stay server-only), optional VOI `economics`, `tier_overlays`, `loss_fallout`, `returning_hooks`, and at least **20 unique** `leads`.
5. Run the CLI harness to verify loading (`$env:PYTHONPATH="src"; .\.venv\Scripts\python.exe -m app.interfaces.cli.harness --chapter <your_slug> --difficulty MEDIUM --offline` on PowerShell).

## Isolation Rules

- Cross-chapter FinOps (`MAX_DAILY_SECONDS_PER_CALLER=600`) applies globally per `caller_id`.
- NPC trust and earned `known_name` (`caller_relationships`) are scoped to `(caller_id, chapter_id)`.
- Case memory (`caller_chapter_memory`) is isolated per preset story; custom stories read trust but never write back.
