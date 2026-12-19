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
