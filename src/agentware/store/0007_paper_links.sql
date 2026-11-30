-- Migration 7 (depth plan, Track 1): the papers a paper cites (references) and the papers that
-- cite it (citations), from Semantic Scholar. Feeds "earlier / later work" and scoop watch.
CREATE TABLE paper_links (
    arxiv_id     TEXT NOT NULL,                      -- the paper we looked up
    direction    TEXT NOT NULL CHECK (direction IN ('references', 'citations')),
    other_id     TEXT NOT NULL,                      -- arXiv id of the other paper
    title        TEXT NOT NULL,
    year         INTEGER,
    influential  INTEGER NOT NULL DEFAULT 0,
    fetched_at   TEXT NOT NULL,
    PRIMARY KEY (arxiv_id, direction, other_id)
);
CREATE INDEX idx_paper_links_other ON paper_links(other_id, direction);

-- When the links of a paper were last fetched (an empty answer is an answer).
CREATE TABLE paper_links_fetched (
    arxiv_id   TEXT PRIMARY KEY,
    fetched_at TEXT NOT NULL
);
