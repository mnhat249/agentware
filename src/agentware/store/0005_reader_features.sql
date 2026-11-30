-- Extend the reader tables introduced by Wave 0.
ALTER TABLE profiles ADD COLUMN name_key TEXT;
ALTER TABLE profiles ADD COLUMN revision INTEGER NOT NULL DEFAULT 0;
UPDATE profiles SET name_key = lower(trim(name));
INSERT INTO profiles(name, description, created_at, name_key)
SELECT 'Default', '', '1970-01-01T00:00:00Z', 'default'
WHERE NOT EXISTS (SELECT 1 FROM profiles WHERE name_key = 'default');

ALTER TABLE feedback RENAME TO feedback_wave0;
CREATE TABLE feedback (
    story_id INTEGER NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('like', 'dislike')),
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    PRIMARY KEY (story_id, profile_id)
);
INSERT OR IGNORE INTO feedback(story_id, kind, profile_id, created_at)
SELECT story_id, kind,
       coalesce((SELECT id FROM profiles WHERE id = f.profile_id),
                (SELECT min(id) FROM profiles WHERE name_key = 'default')),
       created_at
FROM feedback_wave0 f ORDER BY created_at DESC, rowid DESC;
DROP TABLE feedback_wave0;
CREATE INDEX idx_feedback_profile ON feedback(profile_id, created_at);
CREATE TABLE rating_sessions (
    profile_id INTEGER PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
    story_ids TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE reader_events (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER REFERENCES profiles(id) ON DELETE SET NULL,
    story_id INTEGER REFERENCES stories(id) ON DELETE SET NULL,
    story_key INTEGER NOT NULL,
    title TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('read', 'save', 'like')),
    at TEXT NOT NULL
);
CREATE INDEX idx_reader_events_at ON reader_events(at, profile_id);
CREATE TABLE briefing_daily (
    day TEXT NOT NULL,
    story_key INTEGER NOT NULL,
    position INTEGER NOT NULL,
    PRIMARY KEY(day, story_key),
    UNIQUE(day, position)
);

ALTER TABLE queue ADD COLUMN revision INTEGER NOT NULL DEFAULT 0;
INSERT OR IGNORE INTO queue(story_id, bucket, added_at)
SELECT story_id, 'week', saved_at FROM user_state WHERE saved_at IS NOT NULL;
CREATE INDEX idx_queue_expires ON queue(expires_at);

ALTER TABLE takeaways ADD COLUMN cue TEXT NOT NULL DEFAULT '';
ALTER TABLE takeaways ADD COLUMN story_title TEXT NOT NULL DEFAULT '';
ALTER TABLE takeaways ADD COLUMN story_url TEXT;
ALTER TABLE review_cards ADD COLUMN revision INTEGER NOT NULL DEFAULT 0;
ALTER TABLE review_cards ADD COLUMN repetitions INTEGER NOT NULL DEFAULT 0;
CREATE INDEX idx_review_due ON review_cards(due_at);
CREATE TABLE review_daily (
    day TEXT NOT NULL,
    card_id INTEGER NOT NULL,
    position INTEGER NOT NULL,
    grade TEXT,
    PRIMARY KEY(day, card_id),
    UNIQUE(day, position)
);
CREATE TABLE reflections (
    week TEXT NOT NULL,
    scope TEXT NOT NULL,
    note TEXT NOT NULL,
    PRIMARY KEY(week, scope)
);

ALTER TABLE ideas ADD COLUMN title TEXT NOT NULL DEFAULT 'Untitled idea';
ALTER TABLE ideas ADD COLUMN updated_at TEXT;
UPDATE ideas SET updated_at = created_at;
CREATE INDEX idx_ideas_updated ON ideas(updated_at DESC, id DESC);
ALTER TABLE idea_links RENAME TO idea_links_wave0;
CREATE TABLE idea_links (
    idea_id INTEGER NOT NULL REFERENCES ideas(id) ON DELETE CASCADE,
    story_key INTEGER NOT NULL,
    story_id INTEGER REFERENCES stories(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    url TEXT,
    PRIMARY KEY(idea_id, story_key)
);
INSERT INTO idea_links
SELECT l.idea_id, l.story_id, l.story_id, s.title,
       (SELECT url FROM story_sources WHERE story_id = l.story_id ORDER BY url LIMIT 1)
FROM idea_links_wave0 l JOIN stories s ON s.id = l.story_id;
DROP TABLE idea_links_wave0;
CREATE TABLE idea_exports (
    vault TEXT NOT NULL,
    idea_id INTEGER NOT NULL REFERENCES ideas(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    story_keys TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY(vault, idea_id)
);

ALTER TABLE deadlines ADD COLUMN category TEXT NOT NULL DEFAULT '';
ALTER TABLE deadlines ADD COLUMN edition TEXT NOT NULL DEFAULT '';
ALTER TABLE deadlines ADD COLUMN kind TEXT NOT NULL DEFAULT 'submission';
ALTER TABLE deadlines ADD COLUMN timezone TEXT NOT NULL DEFAULT 'UTC';
ALTER TABLE deadlines ADD COLUMN all_day INTEGER NOT NULL DEFAULT 0;
CREATE INDEX idx_deadlines_due ON deadlines(due_at);
