-- Voice NPC Engine — SQLite DDL (WAL + busy_timeout applied in database.py)

-- 1. Cross-chapter per-caller daily FinOps cap (UTC date window)
CREATE TABLE IF NOT EXISTS caller_finops (
    caller_id           TEXT PRIMARY KEY,
    daily_seconds_used  INTEGER NOT NULL DEFAULT 0,
    last_call_date      TEXT NOT NULL DEFAULT '',      -- YYYY-MM-DD (UTC)
    updated_at          TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 2. Story-scoped returning-caller case memory
CREATE TABLE IF NOT EXISTS caller_chapter_memory (
    caller_id           TEXT NOT NULL,
    chapter_id          TEXT NOT NULL DEFAULT 'the_broker',
    last_outcome        TEXT NOT NULL DEFAULT 'NONE',  -- NONE | WON | LOST_SUSPICION | LOST_PATIENCE | LOST_SOLD_TO_RIVAL
    last_difficulty     TEXT NOT NULL DEFAULT 'MEDIUM',-- EASY | MEDIUM | HARD | HELL
    claimed_aliases     TEXT NOT NULL DEFAULT '[]',    -- JSON array
    exposed_weaknesses  TEXT NOT NULL DEFAULT '[]',    -- JSON array
    total_attempts      INTEGER NOT NULL DEFAULT 0,
    wins                INTEGER NOT NULL DEFAULT 0,
    last_call_sid       TEXT,
    last_story_id       TEXT,
    last_lead_id        TEXT,                          -- server-only
    last_verdict_code   TEXT,                          -- populated ONLY after intel_verified = 1
    last_intel_released INTEGER NOT NULL DEFAULT 0,
    last_intel_verified INTEGER NOT NULL DEFAULT 0,
    last_call_ended_at  TEXT,                          -- UTC ISO-8601
    updated_at          TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (caller_id, chapter_id)
);

-- 6. Chapter-wide NPC relationship & identity memory (shared across preset jobs; read-only for custom)
CREATE TABLE IF NOT EXISTS caller_relationships (
    caller_id                     TEXT NOT NULL,
    chapter_id                    TEXT NOT NULL,
    known_name                    TEXT,
    claimed_aliases               TEXT NOT NULL DEFAULT '[]',
    relationship_score            REAL NOT NULL DEFAULT 0.20,
    relationship_stage            TEXT NOT NULL DEFAULT 'STRANGER',
    total_calls                   INTEGER NOT NULL DEFAULT 0,
    wins                          INTEGER NOT NULL DEFAULT 0,
    consecutive_suspicion_losses  INTEGER NOT NULL DEFAULT 0,
    last_outcome                  TEXT NOT NULL DEFAULT 'NONE',
    last_call_sid                 TEXT,
    last_story_id                 TEXT,
    last_call_ended_at            TEXT,
    last_verdict_code             TEXT,
    last_intel_verified           INTEGER NOT NULL DEFAULT 0,
    updated_at                    TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (caller_id, chapter_id)
);

-- 3. Per-call audit log, artifact verification, and Dossier Card source
CREATE TABLE IF NOT EXISTS call_sessions (
    call_sid                TEXT PRIMARY KEY,
    caller_id               TEXT NOT NULL,
    chapter_id              TEXT NOT NULL DEFAULT 'the_broker',
    client_type             TEXT NOT NULL,             -- browser_sdk | us_pstn
    difficulty              TEXT NOT NULL,
    session_intel_sentence  TEXT NOT NULL,
    intel_released          INTEGER NOT NULL DEFAULT 0,
    intel_verified          INTEGER NOT NULL DEFAULT 0,
    call_status             TEXT NOT NULL DEFAULT 'ACTIVE',
    final_state_json        TEXT NOT NULL DEFAULT '{}',
    duration_sec            INTEGER NOT NULL DEFAULT 0,
    created_at              TEXT NOT NULL DEFAULT (datetime('now')),
    ended_at                TEXT
);

-- 4. Global FinOps kill-switch state (persists across container restarts)
CREATE TABLE IF NOT EXISTS system_flags (
    flag_key    TEXT PRIMARY KEY,
    flag_value  TEXT NOT NULL,
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

INSERT OR IGNORE INTO system_flags (flag_key, flag_value)
VALUES ('kill_switch_active', 'false');

CREATE INDEX IF NOT EXISTS idx_sessions_caller
    ON call_sessions(caller_id, chapter_id, created_at DESC);

-- 5. On-demand caller-scoped custom plots (24h TTL, server-only full JSON)
CREATE TABLE IF NOT EXISTS custom_stories (
    story_id    TEXT PRIMARY KEY,
    caller_id   TEXT NOT NULL,
    chapter_id  TEXT NOT NULL,
    story_json  TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    expires_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_custom_stories_owner
    ON custom_stories(caller_id, chapter_id, expires_at);

-- 7. Authenticated deal settlement ledger (idempotent escrow holds)
CREATE TABLE IF NOT EXISTS deal_settlements (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    call_sid        TEXT NOT NULL,
    caller_id       TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    amount_usd      INTEGER NOT NULL,
    rail            TEXT NOT NULL,
    escrow_ref      TEXT NOT NULL,
    status          TEXT NOT NULL,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(call_sid, idempotency_key)
);
