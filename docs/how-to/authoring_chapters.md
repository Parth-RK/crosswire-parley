# Authoring Chapters (Chapter 2+)

Every playable encounter is defined declaratively as a JSON file in `chapters/*.json` and validated at startup by `JsonChapterCatalog` against `ChapterProfile` (`backend/src/app/domain/models/chapter.py`).

You can ship a completely new NPC persona, setting, voice roster, tactic flavor, and win artifact pool **without touching any Python or TypeScript code**.

---

## 1. Quick Workflow

1. Copy `chapters/the_broker.json` to `chapters/<your_slug>.json`.
2. Set `"chapter_id": "<your_slug>"` (must match `^[a-z0-9_]+$` and be unique across `chapters/`).
3. Author your `persona`, `difficulties`, `tactics`, and `artifacts`.
4. Validate immediately with Python or `pytest`:

```bash
cd backend
python -c "from app.infrastructure.chapters.json_catalog import JsonChapterCatalog; c = JsonChapterCatalog(); print([x.chapter_id for x in c.list_all()])"
```

5. Playtest at `$0.00` in the CLI:

```bash
python -m app.interfaces.cli.harness --chapter <your_slug> --difficulty MEDIUM --offline
```

---

## 2. `ChapterProfile` Schema Reference

### Top-Level Metadata

| Field | Type / Constraint | Purpose |
| :--- | :--- | :--- |
| `chapter_id` | `string` (`^[a-z0-9_]+$`) | Unique slug used in URLs, TwiML `<Parameter>`, and `caller_chapter_memory`. |
| `title` | `string` | Header display title in the Companion UI. |
| `subtitle` | `string` | Secondary subtitle under the title. |
| `tagline` | `string` | Short description of the scenario. |
| `version` | `string` | Displayed in the UI header (`v1.0`). |
| `npc_codename` | `string` | Used in UI meter hints and timer copy. |
| `default_difficulty` | `"EASY" \| "MEDIUM" \| "HARD" \| "HELL"` | Default tier when caller omits difficulty (e.g., direct PSTN). |
| `rival_label` | `string` | Rival buyer label shown in UI ticker & timer warnings (e.g., `"line two"`). |
| `artifact_label` | `string` | Heading for the Decrypt Terminal panel. |
| `artifact_match_threshold` | `float` (`50.0`–`100.0`, default `85.0`) | `rapidfuzz.fuzz.ratio` pass threshold. |
| `stt_hints` | `string` | Comma-separated Deepgram STT hint vocabulary injected into `<ConversationRelay hints="...">`. |
| `briefing_steps` | `list[string]` | Numbered counter-intel brief shown below the dialer. |

### `persona` (`PersonaConfig`)

| Field | Purpose |
| :--- | :--- |
| `system_premise` | Core persona & agenda prepended to the Fast Path system prompt. Keep concise so total prompt stays `<600` tokens. |
| `language_rule` | Instruction controlling multilingual / code-switching behavior. |
| `release_prefix` / `release_suffix` | Spoken wrapper around the chosen artifact on `WON`. |
| `idle_warning_line` | Spoken line emitted at `IDLE_SILENCE_WARN_SEC` (`15s`). |
| `blocked_twiml_line` | Spoken `<Say>` text when FinOps/kill-switch rejects an inbound call. |
| `dtmf_reactions` | `digit`, `star` (supports `{time_remaining_sec}`), and `pound` strings. |
| `terminal_lines` | Map with keys `LOST_SUSPICION`, `LOST_PATIENCE`, `LOST_SOLD_TO_RIVAL`. |
| `returning_hooks` | Map with keys `LOST_SUSPICION` (supports `{last_lie}`), `LOST_SOLD_TO_RIVAL`, `WON`. |

### `difficulties` (`EASY`, `MEDIUM`, `HARD`, `HELL`)

All four tiers are required. Each tier defines:
- `label`, `tagline`, `accent`
- `time_limit_sec` (int > 0)
- `win_threshold` (`(0.0, 1.0]`)
- Starting values: `compliance`, `suspicion`, `patience` (`[0.0, 1.0]`)
- Multipliers & decay: `compliance_multiplier`, `suspicion_multiplier`, `patience_decay`
- `opening_line`: Spoken greeting used in TwiML `welcomeGreeting` and Turn-0 history.
- Optional `voice_id`: Overrides `Settings.voice_ids[difficulty]` for this chapter/tier if set (`VOICE_ID-v4-SPEED_STABILITY_SIMILARITY`).

### `tactics` (All 15 `TacticID`s Required)

Every chapter must supply entries for all 12 active tactics (`ACCUSATION_AUDIT`, `MIRRORING`, `LABELING`, `CALIBRATED_QUESTION`, `FRAME_CONTROL`, `ARTIFICIAL_URGENCY`, `EGO_BAITING`, `GUILT_INDUCTION`, `SCARCITY`, `AUTHORITY`, `COMMITMENT_TRAP`, `FINAL_TEST`) and all 3 terminal tactics (`RELEASE_INTEL`, `TERMINATE_HANGUP`, `TERMINATE_SOLD`):

- `name`, `source`, `summary` — Rendered in the UI `TacticBadge` and `DossierModal`.
- `prompt_instruction` — Injected into the Fast Path system prompt when `active_tactic` is selected.
- `fallback_line` — Deterministic spoken line used if the Fast LLM fails or streams empty output.

### `artifacts`

- Minimum **20 unique**, non-empty English sentences (`len >= 20`, no duplicates).
- Keep sentences vivid, unambiguous over telephone audio, and free of obscure proper nouns that Deepgram/ElevenLabs might mangle.

---

## 3. TTS-Safety Guidelines

- Never put stage directions (`*sighs*`, `[laughs]`, `(pauses)`), markdown, emojis, URLs, or SSML tags in `opening_line`, `fallback_line`, `terminal_lines`, or `returning_hooks`.
- Keep every `fallback_line`, `opening_line`, and `terminal_line` under **25 words** so `StreamingSanitizer` never clips mid-thought and ElevenLabs v4 maintains crisp cadence.
