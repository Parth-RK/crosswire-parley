# `docs/00_chapter_addendum.md` — Cross-Doc Reconciliation & `ChapterProfile` Contract

This addendum reconciles minor naming/schema differences across `docs/01`–`06` and locks the declarative **`ChapterProfile`** contract used by the Clean Architecture engine.

---

## 1. Cross-Document Conflict Resolution

| Topic | Earlier Doc Variation | Locked Contract |
| :--- | :--- | :--- |
| **Call Outcomes** | `docs/02 §4` casually mentions `HUNG_UP` / `SOLD_TO_RIVAL`; `docs/02 Handoff §1` and `docs/04 §4` define `LOST_SUSPICION`, `LOST_PATIENCE`, `LOST_SOLD_TO_RIVAL`, `WON`. | **`CallStatus` enum is strictly:** `ACTIVE`, `WON`, `LOST_SUSPICION`, `LOST_PATIENCE`, `LOST_SOLD_TO_RIVAL`. Returning-caller hooks treat `HUNG_UP` as a legacy alias for `LOST_SUSPICION` only when formatting legacy rows. |
| **TTS Clause Word Cap** | Prose refers to `"<25 words"` while `docs/05 §2.1 T1-SAN-02` specifies force-closing at the next clause boundary once streaming exceeds **28 words**. | Prompts instruct **under 25 words**; `StreamingSanitizer` enforces the hard ceiling at **28 words** (`max_words=28`) on non-terminal turns (`enforce_word_limit=False` on `RELEASE_INTEL`). |
| **Repository Layout** | `docs/04 §3` showed `backend/app/...`; intermediate build used `application/backend/` and `application/frontend/`. | **Canonical Clean Architecture layout:** top-level `chapters/`, `docs/`, `backend/src/app/{bootstrap,domain,application,infrastructure,interfaces}`, `backend/tests/{unit,integration}`, and `frontend/`. |
| **Caller Memory & FinOps Scope** | `docs/04 §4` combined memory and daily seconds into one `callers` table. | Split cleanly into `caller_finops` (global cross-chapter `600s/day` UTC cap per `caller_id`) and `caller_chapter_memory` (isolated per `(caller_id, chapter_id)`). |

---

## 2. `ChapterProfile` Contract

Every JSON file in `chapters/*.json` validates into `app.domain.models.chapter.ChapterProfile` (Pydantic v2):

- **Identity & UI Metadata:** `chapter_id`, `title`, `subtitle`, `tagline`, `version`, `npc_codename`, `default_difficulty`, `rival_label`, `artifact_label`, `artifact_match_threshold` (`85.0`), `stt_hints`, `briefing_steps`.
- **Persona (`PersonaConfig`):** `system_premise`, `language_rule`, `release_prefix`, `release_suffix`, `idle_warning_line`, `blocked_twiml_line`, `dtmf_reactions`, `terminal_lines`, `returning_hooks`.
- **Difficulties (`dict[Difficulty, DifficultyConfig]`):** Must contain `EASY`, `MEDIUM`, `HARD`, `HELL` with `time_limit_sec`, `win_threshold`, starting `compliance`/`suspicion`/`patience`, `compliance_multiplier`, `suspicion_multiplier`, `patience_decay`, `accent`, `opening_line`, `label`, `tagline`.
- **Tactics (`dict[TacticID, TacticPattern]`):** Must contain all 15 `TacticID` keys with `name`, `source`, `summary`, `prompt_instruction`, `fallback_line`.
- **Artifacts (`list[str]`):** At least 20 unique non-empty session-bound verification sentences.

---

## 3. Clean Architecture Dependency Boundary

1. `domain/` has **zero** imports from `fastapi`, `twilio`, `litellm`, or `aiosqlite`.
2. `application/` depends only on `domain/` and `typing.Protocol` ports in `application/ports/`.
3. `infrastructure/` implements the repository, LLM gateway, chapter catalog, Twilio, and telemetry adapters.
4. `interfaces/` contains thin FastAPI HTTP routers, WebSocket endpoints, and the local CLI harness.
5. `bootstrap/container.py` is the single Composition Root wiring concrete adapters into application services.
