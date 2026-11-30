-- Migration 5 (depth plan, Track 1): the structured card written for a paper. Every field in
-- `card` carries a quote that was checked against the abstract before it was saved.
CREATE TABLE paper_cards (
    arxiv_id   TEXT PRIMARY KEY REFERENCES paper_meta(arxiv_id) ON DELETE CASCADE,
    card       TEXT NOT NULL,   -- JSON, see summarize/quotes.py
    model      TEXT NOT NULL,
    created_at TEXT NOT NULL
);
