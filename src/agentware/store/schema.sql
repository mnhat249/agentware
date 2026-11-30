-- Agentware schema, migration 1. Timestamps are ISO-8601 UTC text ("...Z").
-- JSON columns hold arrays/objects as text. Enum values are validated in Python
-- (agentware.models), not with CHECK constraints, so adding a value needs no table rebuild.

CREATE TABLE sources (
    id              TEXT PRIMARY KEY,
    kind            TEXT NOT NULL,
    name            TEXT NOT NULL,
    enabled         INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    interval_min    INTEGER NOT NULL DEFAULT 60 CHECK (interval_min > 0),
    state           TEXT NOT NULL DEFAULT 'ok',
    fail_count      INTEGER NOT NULL DEFAULT 0 CHECK (fail_count >= 0),
    paused_until    TEXT,
    last_ok_at      TEXT,
    last_error      TEXT,
    last_item_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE http_cache (
    url           TEXT PRIMARY KEY,
    etag          TEXT,
    last_modified TEXT,
    fetched_at    TEXT NOT NULL
);

CREATE TABLE raw_items (
    id                INTEGER PRIMARY KEY,
    source_id         TEXT NOT NULL REFERENCES sources(id),
    external_id       TEXT NOT NULL,
    url               TEXT NOT NULL,
    canonical_url     TEXT,
    entity_key        TEXT,
    discussion_url    TEXT,
    title             TEXT NOT NULL,
    text              TEXT NOT NULL DEFAULT '',
    author            TEXT,
    published_at      TEXT,
    date_is_estimated INTEGER NOT NULL DEFAULT 0 CHECK (date_is_estimated IN (0, 1)),
    metric_name       TEXT,
    metric_value      REAL,
    source_tags       TEXT NOT NULL DEFAULT '[]',
    fetched_at        TEXT NOT NULL,
    drop_reason       TEXT,
    probation_until   TEXT,
    UNIQUE (source_id, external_id)
);
CREATE INDEX idx_raw_items_canonical_url ON raw_items(canonical_url);
CREATE INDEX idx_raw_items_entity_key ON raw_items(entity_key);

CREATE TABLE stories (
    id            INTEGER PRIMARY KEY,
    title         TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at  TEXT NOT NULL,
    score         REAL NOT NULL DEFAULT 0,
    label         TEXT NOT NULL DEFAULT 'none',
    importance    INTEGER CHECK (importance IS NULL OR importance BETWEEN 1 AND 5),
    topics        TEXT NOT NULL DEFAULT '[]',
    fields        TEXT NOT NULL DEFAULT '[]',
    fields_source TEXT
);
CREATE INDEX idx_stories_score ON stories(score DESC);
CREATE INDEX idx_stories_last_seen_at ON stories(last_seen_at);

CREATE TABLE story_items (
    story_id    INTEGER NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    raw_item_id INTEGER NOT NULL UNIQUE REFERENCES raw_items(id) ON DELETE CASCADE,
    PRIMARY KEY (story_id, raw_item_id)
);

CREATE TABLE story_sources (
    story_id      INTEGER NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    source_id     TEXT NOT NULL REFERENCES sources(id),
    url           TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    PRIMARY KEY (story_id, source_id, url)
);
CREATE INDEX idx_story_sources_story_id ON story_sources(story_id);

CREATE TABLE summaries (
    story_id   INTEGER PRIMARY KEY REFERENCES stories(id) ON DELETE CASCADE,
    status     TEXT NOT NULL,
    reason     TEXT,
    title_en   TEXT,
    intro      TEXT,
    whats_new  TEXT,
    what_for   TEXT,
    model      TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE user_state (
    story_id INTEGER PRIMARY KEY REFERENCES stories(id) ON DELETE CASCADE,
    read_at  TEXT,
    saved_at TEXT
);

CREATE TABLE tombstones (
    fingerprint TEXT PRIMARY KEY,
    deleted_at  TEXT NOT NULL
);

CREATE TABLE star_snapshots (
    entity_key   TEXT NOT NULL,
    metric_value REAL NOT NULL,
    taken_at     TEXT NOT NULL,
    PRIMARY KEY (entity_key, taken_at)
);

CREATE TABLE llm_usage (
    provider        TEXT NOT NULL,
    model           TEXT NOT NULL,
    day_pt          TEXT NOT NULL,
    requests        INTEGER NOT NULL DEFAULT 0,
    tokens          INTEGER NOT NULL DEFAULT 0,
    exhausted_until TEXT,
    PRIMARY KEY (provider, model, day_pt)
);

CREATE TABLE runs (
    id          TEXT PRIMARY KEY,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    status      TEXT NOT NULL,
    trace_file  TEXT,
    counts      TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX idx_runs_started_at ON runs(started_at);

CREATE TABLE settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE glossary (
    id             INTEGER PRIMARY KEY,
    term           TEXT NOT NULL,
    norm_term      TEXT NOT NULL UNIQUE,
    expansion      TEXT,
    explanation    TEXT NOT NULL,
    aliases        TEXT NOT NULL DEFAULT '[]',
    fields         TEXT NOT NULL DEFAULT '[]',
    status         TEXT NOT NULL,
    first_story_id INTEGER REFERENCES stories(id) ON DELETE SET NULL,
    mention_count  INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);

CREATE VIRTUAL TABLE glossary_fts USING fts5(
    term, aliases, expansion,
    content = 'glossary',
    content_rowid = 'id',
    tokenize = 'unicode61 remove_diacritics 2'
);

CREATE TRIGGER glossary_ai AFTER INSERT ON glossary BEGIN
    INSERT INTO glossary_fts(rowid, term, aliases, expansion)
    VALUES (new.id, new.term, new.aliases, new.expansion);
END;

CREATE TRIGGER glossary_ad AFTER DELETE ON glossary BEGIN
    INSERT INTO glossary_fts(glossary_fts, rowid, term, aliases, expansion)
    VALUES ('delete', old.id, old.term, old.aliases, old.expansion);
END;

CREATE TRIGGER glossary_au AFTER UPDATE ON glossary BEGIN
    INSERT INTO glossary_fts(glossary_fts, rowid, term, aliases, expansion)
    VALUES ('delete', old.id, old.term, old.aliases, old.expansion);
    INSERT INTO glossary_fts(rowid, term, aliases, expansion)
    VALUES (new.id, new.term, new.aliases, new.expansion);
END;

CREATE TABLE glossary_mentions (
    term_id  INTEGER NOT NULL REFERENCES glossary(id) ON DELETE CASCADE,
    story_id INTEGER NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    seen_at  TEXT NOT NULL,
    PRIMARY KEY (term_id, story_id)
);
