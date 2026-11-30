-- Migration 7 (depth plan, Track 1): the related-work board of a thread. A claim is a sentence
-- the reader wrote ("Methods that use X"); papers are assigned to it by hand.
CREATE TABLE board_claims (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id INTEGER NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
    text      TEXT NOT NULL,
    position  INTEGER NOT NULL
);

CREATE TABLE board_claim_papers (
    claim_id INTEGER NOT NULL REFERENCES board_claims(id) ON DELETE CASCADE,
    arxiv_id TEXT NOT NULL,
    PRIMARY KEY (claim_id, arxiv_id)
);
