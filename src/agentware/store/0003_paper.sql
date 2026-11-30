-- Migration 3 (depth plan, Track 1): what the scholar APIs say about a paper, and the
-- reader's research threads. Static fields are kept; counts are refreshed by the scholar layer.
CREATE TABLE paper_meta (
    arxiv_id          TEXT PRIMARY KEY,
    story_id          INTEGER REFERENCES stories(id) ON DELETE SET NULL,
    title             TEXT NOT NULL,
    authors           TEXT NOT NULL DEFAULT '[]',   -- JSON list of names
    abstract          TEXT,
    tldr              TEXT,
    venue             TEXT,
    year              INTEGER,
    bibtex            TEXT,
    code_url          TEXT,
    models            TEXT NOT NULL DEFAULT '[]',   -- JSON list of {name,url}
    datasets          TEXT NOT NULL DEFAULT '[]',
    citation_count    INTEGER,
    influential_count INTEGER,
    embedding         BLOB,
    fetched_at        TEXT NOT NULL,
    refreshed_at      TEXT,
    not_found_until   TEXT                          -- cache a miss for 24 h
);
CREATE INDEX idx_paper_meta_story ON paper_meta(story_id);

CREATE TABLE paper_authors (
    arxiv_id  TEXT NOT NULL REFERENCES paper_meta(arxiv_id) ON DELETE CASCADE,
    author_id TEXT,                                  -- Semantic Scholar author id when known
    name      TEXT NOT NULL,
    position  INTEGER NOT NULL,
    PRIMARY KEY (arxiv_id, position)
);

CREATE TABLE threads (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    keywords   TEXT NOT NULL DEFAULT '[]',          -- JSON list
    created_at TEXT NOT NULL,
    seen_at    TEXT                                  -- last time the reader looked
);

CREATE TABLE thread_papers (
    thread_id INTEGER NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
    arxiv_id  TEXT NOT NULL,
    is_seed   INTEGER NOT NULL DEFAULT 0,
    added_at  TEXT NOT NULL,
    PRIMARY KEY (thread_id, arxiv_id)
);

CREATE TABLE followed_authors (
    author_id   TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    followed_at TEXT NOT NULL,
    checked_at  TEXT
);
