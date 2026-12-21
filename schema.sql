CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    email         TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS inspections (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    original_name   TEXT NOT NULL,
    folder          TEXT NOT NULL,            -- relative to UPLOAD_FOLDER
    predicted_label TEXT NOT NULL,
    confidence      REAL NOT NULL,            -- classifier probability, 0..1
    probabilities   TEXT NOT NULL,            -- JSON {class: probability}
    severity        TEXT NOT NULL,            -- None | Low | Medium | High | Unknown
    result          TEXT NOT NULL CHECK (result IN ('PASS', 'FAIL', 'REVIEW')),
    candidates      TEXT NOT NULL DEFAULT '[]', -- JSON, unvalidated OpenCV regions
    model_version   TEXT,
    model_is_demo   INTEGER NOT NULL DEFAULT 1,
    image_width     INTEGER,
    image_height    INTEGER,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_insp_user_created ON inspections(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_insp_result ON inspections(user_id, result);
