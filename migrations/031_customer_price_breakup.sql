-- ============================================================
-- 031: Customer Data — price breakup fields
--
-- Splits finalized_price into its components:
--   finalized_price = base_price + GST + amenities + corpus_fund
-- where GST = base_price * gst_percent / 100.
-- finalized_price remains the stored total used for balance.
-- Idempotent — safe to re-run.
-- ============================================================

ALTER TABLE customers
    ADD COLUMN IF NOT EXISTS base_price  NUMERIC(14,2),
    ADD COLUMN IF NOT EXISTS gst_percent NUMERIC(5,2)  NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS amenities   NUMERIC(14,2) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS corpus_fund NUMERIC(14,2) NOT NULL DEFAULT 0;

ALTER TABLE customers
    ADD CONSTRAINT customers_gst_percent_range CHECK (gst_percent >= 0 AND gst_percent <= 100);

-- Existing rows: no breakup known — treat the finalized price as the
-- base price with 0% GST so totals remain consistent.
UPDATE customers SET base_price = finalized_price WHERE base_price IS NULL;

ALTER TABLE customers ALTER COLUMN base_price SET DEFAULT 0;
ALTER TABLE customers ALTER COLUMN base_price SET NOT NULL;
