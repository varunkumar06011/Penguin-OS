-- Comments setup: scripts 032, 033 and 034 in one. Paste all of it into the Supabase SQL Editor and click Run.

-- ============================================================
-- Migration 032: Site progress updates (photos, comments, notifications)
-- ADDITIVE ONLY: creates new tables and widens the users.role check to
-- include 'worker'. No existing table data is changed or removed.
-- Idempotent — safe to re-run.
--
-- RLS is enabled with NO anon policy: only the server (service-role key,
-- SUPABASE_SERVICE_KEY) can read or write these tables.
-- ============================================================

ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check;
ALTER TABLE users ADD CONSTRAINT users_role_check
    CHECK (role IN ('supervisor','manager','admin','worker'));

CREATE TABLE IF NOT EXISTS progress_updates (
    id           UUID PRIMARY KEY,
    venture_id   TEXT NOT NULL,
    cell_id      TEXT NOT NULL,
    block        TEXT NOT NULL,
    floor        INT  NOT NULL,
    flat         TEXT NOT NULL,
    category     TEXT NOT NULL,
    item_id      TEXT NOT NULL,
    work_label   TEXT NOT NULL,
    status       TEXT NOT NULL,
    status_changed BOOLEAN NOT NULL DEFAULT false,
    note         TEXT NOT NULL DEFAULT '',
    author_id    TEXT NOT NULL,
    author       TEXT NOT NULL,
    author_role  TEXT NOT NULL,
    client_ref   TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_progress_updates_cell ON progress_updates(cell_id);
CREATE INDEX IF NOT EXISTS idx_progress_updates_venture ON progress_updates(venture_id, created_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS idx_progress_updates_ref ON progress_updates(author_id, client_ref);

CREATE TABLE IF NOT EXISTS progress_photos (
    id           UUID PRIMARY KEY,
    update_id    UUID NOT NULL REFERENCES progress_updates(id) ON DELETE CASCADE,
    venture_id   TEXT NOT NULL,
    cell_id      TEXT NOT NULL,
    storage_path TEXT NOT NULL,
    author_id    TEXT NOT NULL,
    author       TEXT NOT NULL,
    client_ref   TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_progress_photos_update ON progress_photos(update_id);
CREATE INDEX IF NOT EXISTS idx_progress_photos_venture ON progress_photos(venture_id);
CREATE INDEX IF NOT EXISTS idx_progress_photos_cell ON progress_photos(cell_id);

CREATE TABLE IF NOT EXISTS progress_comments (
    id           UUID PRIMARY KEY,
    venture_id   TEXT NOT NULL,
    cell_id      TEXT NOT NULL,
    update_id    UUID REFERENCES progress_updates(id) ON DELETE SET NULL,
    photo_id     UUID REFERENCES progress_photos(id) ON DELETE SET NULL,
    body         TEXT NOT NULL,
    author_id    TEXT NOT NULL,
    author       TEXT NOT NULL,
    author_role  TEXT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_progress_comments_cell ON progress_comments(cell_id);
CREATE INDEX IF NOT EXISTS idx_progress_comments_venture ON progress_comments(venture_id);

CREATE TABLE IF NOT EXISTS progress_notifications (
    id           UUID PRIMARY KEY,
    user_id      TEXT NOT NULL,
    kind         TEXT NOT NULL,
    venture_id   TEXT NOT NULL,
    cell_id      TEXT NOT NULL,
    block        TEXT NOT NULL,
    floor        INT  NOT NULL,
    flat         TEXT NOT NULL,
    item_id      TEXT NOT NULL,
    work_label   TEXT NOT NULL,
    actor        TEXT NOT NULL,
    snippet      TEXT NOT NULL DEFAULT '',
    read_at      TIMESTAMPTZ,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_progress_notifications_user ON progress_notifications(user_id, created_at DESC);

ALTER TABLE progress_updates       ENABLE ROW LEVEL SECURITY;
ALTER TABLE progress_photos        ENABLE ROW LEVEL SECURITY;
ALTER TABLE progress_comments      ENABLE ROW LEVEL SECURITY;
ALTER TABLE progress_notifications ENABLE ROW LEVEL SECURITY;


-- ============================================================
-- Migration 033: Comments column (edit / delete / all-flats comments)
-- ADDITIVE ONLY. Run after 032. Idempotent - safe to re-run.
-- Existing remarks stay in cell_data and are not touched.
-- A comment on "all flats" uses '*' as the flat part of cell_id.
-- ============================================================

ALTER TABLE progress_comments ADD COLUMN IF NOT EXISTS author_name TEXT;
ALTER TABLE progress_comments ADD COLUMN IF NOT EXISTS edited_at   TIMESTAMPTZ;
-- Soft delete: the row is kept for audit and hidden from every screen.
ALTER TABLE progress_comments ADD COLUMN IF NOT EXISTS deleted_at  TIMESTAMPTZ;

ALTER TABLE progress_notifications ADD COLUMN IF NOT EXISTS comment_id UUID;


-- ============================================================
-- Migration 034: replies to comments
-- ADDITIVE ONLY. Run after 032 and 033. Idempotent - safe to re-run.
-- ============================================================

ALTER TABLE progress_comments ADD COLUMN IF NOT EXISTS parent_id UUID;

-- Lets the app see the new tables straight away.
NOTIFY pgrst, 'reload schema';
