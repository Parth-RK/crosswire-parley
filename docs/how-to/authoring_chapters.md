# Authoring Chapters (Chapter 2+)

Every playable encounter is a JSON file in `chapters/*.json`, validated at startup by `JsonChapterCatalog` against `ChapterProfile` (`backend/src/app/domain/models/chapter.py`). You can add a new NPC, voice roster, preset plots, VOI pricing, and tactic copy without editing Python or TypeScript.

## 1. Quick Workflow (PowerShell)

1. Copy `chapters/the_broker.json` to `chapters/<your_slug>.json`.
2. Set `"chapter_id": "<your_slug>"` (must match `^[a-z0-9_]+$` and be unique).
3. Keep the chapter shell (`persona`, `difficulties`, `tactics`) plot-agnostic and put 1 or 2 curated plots under `stories`.
4. Validate loading from `backend/`:

```powershell
cd backend
.\.venv\Scripts\activate
python -c "from app.infrastructure.chapters.json_catalog import JsonChapterCatalog; c = JsonChapterCatalog(); print([x.chapter_id for x in c.list_all()])"
```

5. Playtest offline:

```powershell
$env:PYTHONPATH="src"; python -m app.interfaces.cli.harness --chapter <your_slug> --difficulty MEDIUM --offline
```

## 2. Chapter vs. Story

- `ChapterProfile` owns who the NPC is: voice traits, banned phrases, social rules, language rule, DTMF reactions, neutral terminal lines, 4 difficulty curves, and 15 tactics.
- `StoryPack` owns what the call is about: public brief, server-only `npc_context` and `domain_scope`, VOI `economics`, per-tier `tier_overlays`, `loss_fallout`, `returning_hooks`, `callback_hooks`, and secret `leads`.

Keep chapter-level `difficulties[*].opening_line`, `persona.loss_fallout`, and `persona.returning_hooks` neutral so plot names never bleed into custom stories.

## 3. `ChapterProfile` Schema

### Top-Level Fields

| Field | Type / Constraint | Purpose |
| :--- | :--- | :--- |
| `chapter_id` | `string` (`^[a-z0-9_]+$`) | Unique slug used in URLs, TwiML, and memory keys. |
| `title`, `subtitle`, `tagline` | `string` | Header display text in the UI. |
| `version` | `string` | Current reference chapter is `1.5`. |
| `npc_codename` | `string` | Displayed in meters, debriefs, and timers. |
| `default_difficulty` | `EASY \| MEDIUM \| HARD \| HELL` | Fallback tier (used by direct PSTN calls). |
| `rival_label` | `string` | Label for the rival buyer (for example, `"line two"`). |
| `artifact_label` | `string` | Decrypt Terminal heading. |
| `artifact_match_threshold` | `float` (`50.0`–`100.0`, default `85.0`) | `rapidfuzz.fuzz.ratio` pass threshold. |
| `stt_hints` | `string` | Deepgram `<ConversationRelay hints="...">` vocabulary. |
| `briefing_steps` | `list[string]` | Mechanics list shown inside the collapsed `Mechanics` disclosure. |
| `allows_custom_story` | `bool` (default `true`) | Enables `+ Custom` and `POST /api/custom-story` (`STORY_RATE_LIMIT_PER_HOUR`, default `5/hr`). |
| `default_story_id` | `string` | Preset `story_id` selected by default. |
| `custom_story_examples` | `list[string]` (max 6) | 1-click premise chips shown in the custom drawer. |
| `stories` | `list[StoryPack]` | Curated preset stories for this chapter. |

### `persona` (`PersonaConfig`)

| Field | Purpose |
| :--- | :--- |
| `system_premise` | Plot-agnostic persona framing for the fast prompt. |
| `language_rule` | Controls multilingual and code-switching replies. |
| `release_prefix` / `release_suffix` | Spoken wrapper around the verbatim lead sentence on `WON`. |
| `idle_warning_line` | Line spoken at `IDLE_SILENCE_WARN_SEC` (`15s`). |
| `blocked_twiml_line` | `<Say>` text when FinOps or kill-switch rejects a call. |
| `voice_traits` | Tone and cadence rules for the fast speaker. |
| `banned_phrases` | Clichés discouraged in prompts, stripped from custom openings, and checked at runtime via contraction expansion (so `"Talk's cheap"` matches `"talk is cheap"`). |
| `social_rules` | Realism rules (for example, raising a bid is normal bargaining). |
| `dtmf_reactions` | `digit`, `star` (`{time_remaining_sec}`), and `pound` responses. |
| `terminal_lines` | Map with `LOST_SUSPICION`, `LOST_PATIENCE`, `LOST_SOLD_TO_RIVAL`. |
| `loss_fallout` | Neutral fallback map for post-loss aftermath. |
| `returning_hooks` | Neutral fallback map (`LOST_SUSPICION` supports `{last_lie}`). |
| `callback_hooks` | Optional short-recency hooks keyed by `WON_VERIFIED_IMMEDIATE`, `WON_UNVERIFIED_IMMEDIATE`, `LOST_SUSPICION_IMMEDIATE`, `LOST_PATIENCE_IMMEDIATE`, `LOST_SOLD_TO_RIVAL_IMMEDIATE`. Supports `{known_name}`, `{known_name_prefix}`, `{verdict_short}`, `{last_verdict_code}`, `{last_lie}`. |
| `name_ask_hint` | Prompt hint used when warmth gates allow asking the caller's name. |
| `repeat_intel_refusal_hint` | Prompt hint refusing to repeat an unverified lead from the previous call. |
| `deal_refusal_hints` | Optional map with `bluff_paid` and `over_budget` refusal guidance injected into the `DEAL:` block. |

### `difficulties` & `tactics`

- All four `difficulties` (`EASY`, `MEDIUM`, `HARD`, `HELL`) are required: `label`, `tagline`, `accent`, optional `speech_style`, `time_limit_sec`, `win_threshold`, starting `compliance` / `suspicion` / `patience`, `compliance_multiplier`, `suspicion_multiplier`, `patience_decay`, neutral `opening_line`, and optional `voice_id`.
- All 15 `tactics` (12 active + 3 terminal) are required: `name`, `source`, `summary`, optional `objective`, `tone_shift`, `anti_pattern`, `prompt_instruction`, and a `<25`-word `fallback_line`.

## 4. `StoryPack` Schema (`stories[*]`)

| Field | Type / Constraint | Exposure & Purpose |
| :--- | :--- | :--- |
| `story_id` | `string` (`^[a-z0-9_]+$`, max 64) | Unique within the chapter (`dyn_<hex12>` reserved for generated plots). |
| `source` | `"preset" \| "custom"` | Presets require `>= 20` unique leads; custom plots hold 1. |
| `title` | `string` (max 64) | Short tab label in the Case Dossier card. |
| `brief` | `StoryBrief` | Public fields (`case_code`, `hook`, `player_role`, `situation`, `objective`, `rival_threat`, `cover_angles`) plus server-only `npc_context` and `domain_scope`. |
| `economics` | `StoryEconomics \| None` | Optional VOI pricing block (defaults to `CORPORATE` bracket if omitted). Never exposed raw in `GET /api/chapters`. |
| `tier_overlays` | `dict[Difficulty, TierStoryOverlay]` | Per-tier `tier_label`, `tier_stakes`, and plot-authentic `opening_line`. |
| `loss_fallout` | `dict[str, str]` | Post-loss aftermath attached only to `SESSION_ENDED`. |
| `returning_hooks` | `dict[str, str]` | Plot-specific Call 2+ greetings. |
| `callback_hooks` | `dict[str, str]` | Plot-specific immediate/recent callback overrides. |
| `leads` | `list[IntelLead]` | Server-only until `POST /api/verify-intel` succeeds. |

### `economics` (`StoryEconomics`)

```json
"economics": {
  "currency": "USD",
  "exposure_usd": 14000000,
  "lead_scope_share": 0.35,
  "p_actionable": 0.60,
  "net_recovery_factor": 0.85,
  "broker_fee_rate": 0.16,
  "basis_note": "missing port account before 08:00 audit"
}
```

The engine computes `market_clearing_price = round_speech(exposure_usd * lead_scope_share * p_actionable * net_recovery_factor * broker_fee_rate)` and scales ask, walkaway floor, rival band/ceiling, and caller budget cap per tier. For custom stories, the LLM returns only a `stakes_tier` enum (`LOCAL`, `CORPORATE`, `INSTITUTIONAL`, `SOVEREIGN`) and `story_validator.py` maps the exposure in Python.

### `leads` (`IntelLead`)

Each lead pairs a unique spoken sentence with its post-decrypt reveal:

```json
{
  "lead_id": "zurich_shell",
  "sentence": "The wire traces back to a shell company in Zurich.",
  "verdict_code": "TRACE // ZURICH SHELL",
  "epilogue": "Meridian's missing fourteen million routed through a dormant Zurich clearing entity created forty-eight hours before the audit. Your team freezes the account before the morning sweep.",
  "consequence_stamp": "FUNDS FROZEN / AUDIT REDIRECTED",
  "next_hook": "That shows where the money landed, not who opened the door inside Meridian."
}
```

Never place `leads[*].sentence` or `epilogue` inside `brief`, `opening_line`, or `tier_overlays`.

## 5. Memory Scoping & Custom Plots

- The default story writes case memory under `chapter_id`; alternate preset stories use `f"{chapter_id}:{story_id}"`.
- NPC relationship score, stage, and earned `known_name` are shared across preset stories under `(caller_id, chapter_id)`.
- Custom stories (`POST /api/custom-story`) are stored for 24 hours in `custom_stories` bound to `(story_id, caller_id)`. They read `caller_relationships` for continuity without writing back to relationship or case memory.

## 6. TTS-Safety Guidelines

- Avoid stage directions (`*sighs*`, `[laughs]`, `(pauses)`), markdown, emojis, URLs, and SSML tags in `opening_line`, `fallback_line`, `terminal_lines`, `returning_hooks`, and `callback_hooks`.
- Target under 25 words for every authored spoken line so replies fit comfortably below `StreamingSanitizer`'s 28-word hard cap (+ 6-word clause grace).
