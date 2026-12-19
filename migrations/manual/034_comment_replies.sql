-- ============================================================
-- Migration 034: replies to comments
-- ADDITIVE ONLY. Run after 032 and 033. Idempotent - safe to re-run.
-- ============================================================

ALTER TABLE progress_comments ADD COLUMN IF NOT EXISTS parent_id UUID;
