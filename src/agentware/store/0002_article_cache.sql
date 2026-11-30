-- Migration 2 (S04): article text fetched for summaries, so a page is read once a day.
CREATE TABLE article_cache (
    url        TEXT PRIMARY KEY,
    text       TEXT NOT NULL,
    source     TEXT NOT NULL,   -- keenable | keenable_public | local
    fetched_at TEXT NOT NULL
);
