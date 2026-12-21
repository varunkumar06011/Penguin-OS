-- ============================================================
-- Migration 035: Site Updates photo gallery + V Grand Infra website sync
-- ADDITIVE ONLY: one new table. Nothing existing is changed or removed.
-- Idempotent - safe to re-run. Run after 032-034.
--
-- One row per photo. Photos are kept in the existing private
-- `progress-photos` Storage bucket (under gallery/). A photo is sent to the
-- public website only after a manager sets is_public = true.
--
-- RLS is enabled with NO anon policy: only the server (service-role key,
-- SUPABASE_SERVICE_KEY) can read or write this table.
-- ============================================================

CREATE TABLE IF NOT EXISTS site_gallery_photos (
    id               UUID PRIMARY KEY,
    venture_id       TEXT NOT NULL,
    project_name     TEXT NOT NULL,
    category         TEXT NOT NULL,
    note             TEXT NOT NULL DEFAULT '',
    storage_path     TEXT NOT NULL,
    thumb_path       TEXT NOT NULL,
    content_hash     TEXT NOT NULL,
    taken_at         TIMESTAMPTZ NOT NULL,
    day_name         TEXT NOT NULL,          -- e.g. Monday   (IST)
    photo_date       DATE NOT NULL,          -- IST calendar date
    photo_time       TEXT NOT NULL,          -- e.g. 02:35 PM (IST)
    uploaded_by      TEXT NOT NULL,
    uploaded_by_id   TEXT NOT NULL,
    uploaded_by_name TEXT,
    client_ref       TEXT,
    is_public        BOOLEAN NOT NULL DEFAULT false,
    public_by        TEXT,
    public_at        TIMESTAMPTZ,
    -- private | pending | syncing | synced | failed
    sync_status      TEXT NOT NULL DEFAULT 'private',
    sync_attempts    INT  NOT NULL DEFAULT 0,
    sync_error       TEXT,
    sync_started_at  TIMESTAMPTZ,
    synced_at        TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- A retried request (slow network) or the same picture sent twice never
-- creates a second row.
CREATE UNIQUE INDEX IF NOT EXISTS idx_site_gallery_ref  ON site_gallery_photos(uploaded_by_id, client_ref);
CREATE UNIQUE INDEX IF NOT EXISTS idx_site_gallery_hash ON site_gallery_photos(venture_id, content_hash);
CREATE INDEX IF NOT EXISTS idx_site_gallery_venture ON site_gallery_photos(venture_id, taken_at DESC);
CREATE INDEX IF NOT EXISTS idx_site_gallery_sync    ON site_gallery_photos(sync_status);

ALTER TABLE site_gallery_photos ENABLE ROW LEVEL SECURITY;
