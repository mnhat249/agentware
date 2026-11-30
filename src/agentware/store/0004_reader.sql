-- Migration 4 (depth plan, Track 2): what the reader tells the app (likes, profiles, queue,
-- notes, review). No network data here; see 0003_paper.sql for paper metadata.
CREATE TABLE feedback (
    story_id   INTEGER NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    kind       TEXT NOT NULL CHECK (kind IN ('like', 'dislike')),
    profile_id INTEGER,
    created_at TEXT NOT NULL,
    PRIMARY KEY (story_id, profile_id)
);

CREATE TABLE profiles (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE TABLE profile_seeds (
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    arxiv_id   TEXT NOT NULL,
    PRIMARY KEY (profile_id, arxiv_id)
);

CREATE TABLE queue (
    story_id   INTEGER PRIMARY KEY REFERENCES stories(id) ON DELETE CASCADE,
    bucket     TEXT NOT NULL CHECK (bucket IN ('now', 'week', 'someday')),
    why        TEXT NOT NULL DEFAULT '',
    added_at   TEXT NOT NULL,
    expires_at TEXT
);

CREATE TABLE takeaways (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    story_id   INTEGER REFERENCES stories(id) ON DELETE SET NULL,
    text       TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE review_cards (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    kind       TEXT NOT NULL CHECK (kind IN ('term', 'takeaway')),
    ref_id     INTEGER NOT NULL,
    interval_d INTEGER NOT NULL DEFAULT 1,
    ease       REAL NOT NULL DEFAULT 2.5,
    due_at     TEXT NOT NULL,
    UNIQUE (kind, ref_id)
);

CREATE TABLE ideas (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    text       TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE idea_links (
    idea_id  INTEGER NOT NULL REFERENCES ideas(id) ON DELETE CASCADE,
    story_id INTEGER NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    PRIMARY KEY (idea_id, story_id)
);

CREATE TABLE deadlines (
    id       TEXT PRIMARY KEY,                       -- conference id + year
    name     TEXT NOT NULL,
    due_at   TEXT NOT NULL,
    url      TEXT,
    fetched_at TEXT NOT NULL
);
