# `docs/specs/00_chapter_addendum.md`: Cross-Doc Contracts & Chapter Schema

This document defines the shared naming, schema, and boundary rules referenced across `docs/specs/01` through `05`. Chapters supply domain content (persona, stories, leads, tuning); the engine itself stays chapter-agnostic.

## 1. Shared Contracts

| Topic | Contract |
| :--- | :--- |
| Call outcomes (`CallStatus`) | `ACTIVE`, `WON`, `LOST_SUSPICION`, `LOST_PATIENCE`, `LOST_SOLD_TO_RIVAL`. Legacy labels such as `HUNG_UP` must map to `LOST_SUSPICION` only when reading old rows. |
| Spoken word limits | Prompts target under 25 words per non-terminal turn. `StreamingSanitizer` enforces a 28-word hard ceiling (plus a 6-word clause grace) on non-terminal turns and disables the cap on `RELEASE_INTEL`. |
| Repository layout | Top-level `chapters/`, `docs/`, `backend/src/app/{bootstrap,domain,application,infrastructure,interfaces}`, `backend/tests/{unit,integration}`, and `frontend/`. |
| Persistence split | Separate global FinOps quotas (`caller_finops`), chapter-wide trust/identity (`caller_relationships`), story-scoped case memory (`caller_chapter_memory`), caller-owned generated plots (`custom_stories`), and idempotent escrow audit rows (`deal_settlements`), plus `call_sessions` and `system_flags`. |
| Chapter vs. story | `ChapterProfile` defines who the NPC is (persona, rules, tactics, difficulty curves). `StoryPack` defines what the call is about (brief, server-only context, optional VOI `economics`, overlays, hooks, and secret `leads`). |

## 2. `ChapterProfile` & `StoryPack` Contract

Every JSON file in `chapters/*.json` validates into `app.domain.models.chapter.ChapterProfile` (Pydantic v2) at startup:

- Identity and UI metadata: `chapter_id` (`^[a-z0-9_]+$`), `title`, `subtitle`, `tagline`, `version`, `npc_codename`, `default_difficulty`, `rival_label`, `artifact_label`, `artifact_match_threshold` (`50.0`–`100.0`, default `85.0`), `stt_hints`, `briefing_steps`, `allows_custom_story`, `default_story_id`, `custom_story_examples`.
- Persona (`PersonaConfig`): `system_premise`, `language_rule`, `release_prefix`, `release_suffix`, `idle_warning_line`, `blocked_twiml_line`, `voice_traits`, `banned_phrases`, `social_rules`, `dtmf_reactions`, `terminal_lines`, `loss_fallout`, `returning_hooks`, `callback_hooks`, `name_ask_hint`, `repeat_intel_refusal_hint`, `deal_refusal_hints`. Keep persona text plot-agnostic so custom stories do not inherit preset plot details.
- Difficulties (`dict[Difficulty, DifficultyConfig]`): all 4 keys (`EASY`, `MEDIUM`, `HARD`, `HELL`) with `label`, `tagline`, `accent`, optional `speech_style`, `time_limit_sec`, `win_threshold`, starting `compliance` / `suspicion` / `patience`, `compliance_multiplier`, `suspicion_multiplier`, `patience_decay`, neutral `opening_line`, and optional `voice_id`.
- Tactics (`dict[TacticID, TacticPattern]`): all 15 `TacticID` keys (12 active, 3 terminal) with `name`, `source`, `summary`, optional `objective`, `tone_shift`, `anti_pattern`, `prompt_instruction`, and a `<25`-word `fallback_line`.
- Stories (`list[StoryPack]`): each preset story supplies `story_id`, `source`, `title`, `brief` (public fields plus server-only `npc_context` and `domain_scope`), optional `economics`, `tier_overlays`, `loss_fallout`, `returning_hooks`, `callback_hooks`, and at least 20 unique `leads` (`IntelLead`: `lead_id`, `sentence`, `verdict_code`, `epilogue`, `consequence_stamp`, `next_hook`). Custom stories hold 1 generated lead and must pass `story_validator.py`.

## 3. Hexagonal Dependency Boundary

1. `domain/` and `application/` import zero vendor/framework libraries (`fastapi`, `starlette`, `twilio`, `litellm`, `aiosqlite`). An AST test in `backend/tests/unit/domain/test_psych_engine.py` enforces this rule.
2. `application/` depends only on `domain/` and `typing.Protocol` ports in `application/ports/`.
3. `infrastructure/` implements repository, LLM gateway, chapter catalog, Twilio, and telemetry ports.
4. `interfaces/` contains thin HTTP routers, WebSocket endpoints, and the local CLI harness sharing the same orchestrator.
5. `bootstrap/container.py` is the single composition root wiring adapters into services at startup.
