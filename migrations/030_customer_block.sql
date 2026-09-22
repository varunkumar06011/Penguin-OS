-- ============================================================
-- 030: Customer Data — block field on customers
--
-- Adds `block` so flats with the same number in different blocks
-- (e.g. A-101 vs B-101) map to the correct customer record in
-- Instant Reports. Idempotent — safe to re-run.
-- ============================================================

ALTER TABLE customers
    ADD COLUMN IF NOT EXISTS block TEXT;

CREATE INDEX IF NOT EXISTS idx_customers_block ON customers(block);
