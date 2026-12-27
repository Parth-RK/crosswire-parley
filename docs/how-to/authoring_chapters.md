# Authoring Chapters (Chapter 2+)

Every playable encounter is defined declaratively as a JSON file in `chapters/*.json` and validated at startup by `JsonChapterCatalog` against `ChapterProfile` (`backend/src/app/domain/models/chapter.py`).

You can ship a completely new NPC persona, setting, voice roster, tactic flavor, preset stories, and win-lead pool **without touching any Python or TypeScript code**.

---

## 1. Quick Workflow

1. Copy `chapters/the_broker.json` to `chapters/<your_slug>.json`.
2. Set `"chapter_id": "<your_slug>"` (must match `^[a-z0-9_]+$` and be unique across `chapters/`).
3. Author your neutral chapter shell (`persona`, `difficulties`, `tactics`) and 1–2 preset plots under `stories` (`StoryPack`).
4. Validate immediately with Python or `pytest`:

```bash
cd backend
python -c "from app.infrastructure.chapters.json_catalog import JsonChapterCatalog; c = JsonChapterCatalog(); print([x.chapter_id for x in c.list_all()])"
```

5. Playtest locally in the CLI:

```bash
PYTHONPATH=src python -m app.interfaces.cli.harness --chapter <your_slug> --difficulty MEDIUM --offline
```

---

## 2. Chapter (*WHO*) vs. Story (*WHAT*)

Keep the chapter shell plot-agnostic so players can switch preset stories or generate custom plots without cross-story bleed:

- **Chapter (`ChapterProfile`)** owns who the NPC is: voice traits, banned phrases, social rules, language rule, DTMF reactions, neutral terminal lines, 4 difficulty curves, and 15 tactics.
- **Story (`StoryPack`)** owns what the call is about: the case brief, per-tier stakes and greetings (`tier_overlays`), `loss_fallout`, `returning_hooks`, and the secret `leads` pool.

Keep chapter-level `difficulties[*].opening_line`, `persona.loss_fallout`, and `persona.returning_hooks` neutral as fallbacks so no plot names leak into custom stories.

---

## 3. `ChapterProfile` Schema Reference

### Top-Level Metadata

| Field | Type / Constraint | Purpose |
| :--- | :--- | :--- |
| `chapter_id` | `string` (`^[a-z0-9_]+$`) | Unique slug used in URLs, TwiML `<Parameter>`, and `caller_chapter_memory`. |
| `title` | `string` | Header display title in the Companion UI. |
| `subtitle` | `string` | Secondary subtitle under the title. |
| `tagline` | `string` | Short description of the chapter. |
| `version` | `string` | Displayed in the UI header (`v1.3`). |
| `npc_codename` | `string` | Used in UI meter hints, debriefs, and timer copy. |
| `default_difficulty` | `"EASY" \| "MEDIUM" \| "HARD" \| "HELL"` | Default tier when caller omits difficulty (e.g., direct PSTN). |
| `rival_label` | `string` | Rival buyer label shown in UI ticker & timer warnings (e.g., `"line two"`). |
| `artifact_label` | `string` | Heading for the Decrypt Terminal panel. |
| `artifact_match_threshold` | `float` (`50.0`–`100.0`, default `85.0`) | `rapidfuzz.fuzz.ratio` pass threshold. |
| `stt_hints` | `string` | Comma-separated Deepgram STT hint vocabulary injected into `<ConversationRelay hints="...">`. |
| `briefing_steps` | `list[string]` | Mechanics steps shown inside the collapsed `Mechanics` disclosure in the Case Dossier card. |
| `allows_custom_story` | `bool` (default `true`) | Enables the inline `+ Custom` tab and `POST /api/custom-story` for this chapter. |
| `default_story_id` | `string` | Preset `story_id` selected on initial load and used as fallback when no `story_id` is passed. |
| `custom_story_examples` | `list[string]` (max 6) | Short 1-click premise chips shown in the `+ Custom` drawer and used by **Surprise me**. |
| `stories` | `list[StoryPack]` | 1–2 curated preset stories scoped under this chapter. |

### `persona` (`PersonaConfig`)

| Field | Purpose |
| :--- | :--- |
| `system_premise` | Core persona & agenda prepended to the Fast Path system prompt. Keep plot-agnostic and concise. |
| `language_rule` | Instruction controlling multilingual / code-switching behavior. |
| `release_prefix` / `release_suffix` | Spoken wrapper around the chosen lead sentence on `WON`. |
| `idle_warning_line` | Spoken line emitted at `IDLE_SILENCE_WARN_SEC` (`15s`). |
| `blocked_twiml_line` | Spoken `<Say>` text when FinOps/kill-switch rejects an inbound call. |
| `voice_traits` | Optional tone/cadence hints guiding the Fast speaker. |
| `banned_phrases` | Optional cliché words/phrases discouraged in Fast replies and stripped from generated custom openings. |
| `social_rules` | Optional realism rules (e.g., raising a bid is normal bargaining, never a lie). |
| `dtmf_reactions` | `digit`, `star` (supports `{time_remaining_sec}`), and `pound` strings. |
| `terminal_lines` | Map with keys `LOST_SUSPICION`, `LOST_PATIENCE`, `LOST_SOLD_TO_RIVAL`. |
| `loss_fallout` | Neutral fallback map with keys `LOST_SUSPICION`, `LOST_PATIENCE`, `LOST_SOLD_TO_RIVAL`. |
| `returning_hooks` | Neutral fallback map with keys `LOST_SUSPICION` (supports `{last_lie}`), `LOST_SOLD_TO_RIVAL`, `LOST_PATIENCE`, `WON`. |

### `difficulties` (`EASY`, `MEDIUM`, `HARD`, `HELL`)

All four tiers are required. Each tier defines:
- `label`, `tagline`, `accent`, and optional `speech_style`
- `time_limit_sec` (int > 0)
- `win_threshold` (`(0.0, 1.0]`)
- Starting values: `compliance`, `suspicion`, `patience` (`[0.0, 1.0]`)
- Multipliers & decay: `compliance_multiplier`, `suspicion_multiplier`, `patience_decay`
- `opening_line`: Neutral fallback greeting used when a story overlay omits one.
- Optional `voice_id`: Overrides `Settings.voice_ids[difficulty]` for this chapter/tier if set (`VOICE_ID-v4-SPEED_STABILITY_SIMILARITY`).

### `tactics` (All 15 `TacticID`s Required)

Every chapter must supply entries for all 12 active tactics (`ACCUSATION_AUDIT`, `MIRRORING`, `LABELING`, `CALIBRATED_QUESTION`, `FRAME_CONTROL`, `ARTIFICIAL_URGENCY`, `EGO_BAITING`, `GUILT_INDUCTION`, `SCARCITY`, `AUTHORITY`, `COMMITMENT_TRAP`, `FINAL_TEST`) and all 3 terminal tactics (`RELEASE_INTEL`, `TERMINATE_HANGUP`, `TERMINATE_SOLD`):

- `name`, `source`, `summary` — Rendered in the UI `TacticBadge` and `DossierModal`.
- `objective`, `tone_shift`, `anti_pattern` — Optional craft guidance injected into the Fast Path prompt.
- `prompt_instruction` — Fallback tactic brief if `objective` is omitted.
- `fallback_line` — Deterministic spoken line used if the Fast LLM fails or streams empty output.

---

## 4. `StoryPack` Schema (`stories[*]`)

Each preset story in `stories` uses the same `StoryPack` contract as LLM-generated custom plots (`source: "custom"`).

| Field | Type / Constraint | Exposure & Purpose |
| :--- | :--- | :--- |
| `story_id` | `string` (`^[a-z0-9_]+$`, max 64) | Unique within the chapter (`dyn_<hex12>` is reserved for generated plots). |
| `source` | `"preset" \| "custom"` | Preset stories require ≥20 leads; custom stories hold 1. |
| `title` | `string` (max 64) | Short tab label inside the Case Dossier card (e.g., `"09 Meridian"`). |
| `brief` | `StoryBrief` | Public briefing fields + server-only prompt boundaries (below). |
| `tier_overlays` | `dict[Difficulty, TierStoryOverlay]` | Per-tier `tier_label`, `tier_stakes`, and plot-authentic `opening_line`. |
| `loss_fallout` | `dict[str, str]` | Post-loss in-world aftermath attached **only** to `SESSION_ENDED` events. |
| `returning_hooks` | `dict[str, str]` | Plot-specific Call 2+ greetings (`LOST_SUSPICION` supports `{last_lie}`). |
| `leads` | `list[IntelLead]` | **Server-only** until `POST /api/verify-intel` succeeds. |

### `brief` (`StoryBrief`)

- **Public (returned by `GET /api/chapters` & `POST /api/custom-story`):** `case_code`, `hook`, `player_role`, `situation`, `objective`, `rival_threat`, `cover_angles` (up to 4 `{label, hint}` items — keep non-prescriptive).
- **Server-only (never serialized to UI or WebSockets):**
  - `npc_context`: Concise (~25–35 words) summary injected into the Fast Path prompt describing what the NPC holds and guards.
  - `domain_scope`: Topic boundary injected into the Slow analyst prompt so off-topic caller inventions score as low-credibility stalling rather than derailing the plot.

### `tier_overlays` (`TierStoryOverlay`)

Keyed by `EASY`, `MEDIUM`, `HARD`, `HELL`:

```json
"tier_overlays": {
  "EASY": {
    "tier_label": "Layer 01 — The Leak",
    "tier_stakes": "Street courier's handoff window. Line two sent a junior cleaner.",
    "opening_line": "Yo, right line. Three minutes before line two buries this lead. What's your angle?"
  }
}
```

- `tier_label` and `tier_stakes` are public and update live in the Case Dossier card when switching tiers.
- `opening_line` is used by `POST /twiml` for `<ConversationRelay welcomeGreeting="...">` and Turn-0 history.

### `leads` (`IntelLead`)

- Preset stories require **at least 20 unique**, non-empty sentences and unique `lead_id`s (`^[a-z0-9_]+$`).
- Each lead pairs its spoken secret sentence with its post-decrypt reveal:

```json
{
  "lead_id": "zurich_shell",
  "sentence": "The wire traces back to a shell company in Zurich.",
  "verdict_code": "TRACE // ZURICH SHELL",
  "epilogue": "Meridian's missing fourteen million routed through a dormant Zurich clearing entity created forty-eight hours before the audit. Your team freezes the account before the morning sweep.",
  "consequence_stamp": "FUNDS FROZEN — AUDIT REDIRECTED",
  "next_hook": "That only shows where the money landed—not who opened the door inside Meridian."
}
```

- `leads[*].sentence` and `epilogue` are **never** exposed in `GET /api/chapters`, `WS /ws/ui/{caller_id}`, `POST /api/custom-story`, or pre-win Fast prompts.
- Legacy chapters using top-level `story` / `leads` / `artifacts` remain valid and are normalized automatically into `stories`.

### Memory Scoping

- The chapter's `default_story_id` stores returning-caller memory under `chapter_id`.
- Alternate preset stories isolate memory under `f"{chapter_id}:{story_id}"`.
- Custom stories (`source: "custom"`) never read or overwrite preset returning-caller memory and skip `returning_hooks`.

---

## 5. Custom Plot Generation Notes

- Generated plots are requested **before dialing** via `POST /api/custom-story`, validated by `domain/services/story_validator.py`, and stored in SQLite `custom_stories` with a 24h TTL scoped to `(story_id, caller_id)`.
- Provide 3–4 crisp `custom_story_examples` in the chapter JSON so players have one-click premises that match the NPC's world.
- Generated plots can never alter `difficulties`, `win_threshold`, `tactics`, or `time_limit_sec`.

---

## 6. TTS-Safety Guidelines

- Never put stage directions (`*sighs*`, `[laughs]`, `(pauses)`), markdown, emojis, URLs, or SSML tags in `opening_line`, `fallback_line`, `terminal_lines`, or `returning_hooks`.
- Keep every `fallback_line`, `opening_line`, and `terminal_line` under **25 words** so `StreamingSanitizer` never clips mid-thought and ElevenLabs v4 maintains crisp cadence.
