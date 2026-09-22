-- ============================================================
-- Migration 029: Customer Data Module (Admin)
-- Tracks customers (flat buyers), a credit/debit payment ledger
-- per customer, and uploaded customer documents.
-- Org-scoped tenancy, RLS "Allow all" for anon, soft-delete on
-- ledger entries, and a BEFORE DELETE trigger that blocks
-- hard-deleting customers (financial audit trail).
-- Idempotent — safe to re-run.
-- ============================================================

-- -----------------------------------------------------------
-- 1. customers: per-customer flat purchase records
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS customers (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id          UUID NOT NULL,
    venture_id      TEXT,
    customer_name   TEXT NOT NULL,
    flat_no         TEXT NOT NULL,
    finalized_price NUMERIC(14,2) NOT NULL CHECK (finalized_price > 0),
    phone_number    TEXT NOT NULL,
    notes           TEXT DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','closed','cancelled')),
    created_by      TEXT,
    updated_by      TEXT,
    created_at      TIMESTAMPTZ DEFAULT now(),
    updated_at      TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_customers_org ON customers(org_id);
CREATE INDEX IF NOT EXISTS idx_customers_venture ON customers(venture_id);

ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'customers' AND policyname = 'Allow all'
    ) THEN
        CREATE POLICY "Allow all" ON customers FOR ALL TO anon USING (true) WITH CHECK (true);
    END IF;
END $$;

-- Trigger to keep updated_at current
CREATE OR REPLACE FUNCTION update_customers_updated_at()
RETURNS trigger AS $$
BEGIN
    new.updated_at = now();
    RETURN new;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_update_customers_updated_at ON customers;
CREATE TRIGGER trg_update_customers_updated_at
    BEFORE UPDATE ON customers
    FOR EACH ROW EXECUTE FUNCTION update_customers_updated_at();

-- -----------------------------------------------------------
-- 2. customer_payments: credit/debit ledger per customer
--    Soft-deleted only (is_deleted flag) — no hard deletes.
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS customer_payments (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id     UUID NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
    entry_date      DATE NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    mode_of_payment TEXT NOT NULL DEFAULT 'cash' CHECK (mode_of_payment IN ('cash','upi','card','cheque','bank_transfer','other')),
    credit_amount   NUMERIC(14,2) NOT NULL DEFAULT 0 CHECK (credit_amount >= 0),
    debit_amount    NUMERIC(14,2) NOT NULL DEFAULT 0 CHECK (debit_amount >= 0),
    reference       TEXT DEFAULT '',
    is_deleted      BOOLEAN NOT NULL DEFAULT FALSE,
    deletion_reason TEXT DEFAULT '',
    deleted_by      TEXT,
    deleted_at      TIMESTAMPTZ,
    recorded_by     TEXT,
    created_at      TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT customer_payments_nonzero_amounts CHECK (credit_amount > 0 OR debit_amount > 0)
);

CREATE INDEX IF NOT EXISTS idx_customer_payments_customer ON customer_payments(customer_id);

ALTER TABLE customer_payments ENABLE ROW LEVEL SECURITY;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'customer_payments' AND policyname = 'Allow all'
    ) THEN
        CREATE POLICY "Allow all" ON customer_payments FOR ALL TO anon USING (true) WITH CHECK (true);
    END IF;
END $$;

-- -----------------------------------------------------------
-- 3. customer_documents: files uploaded per customer
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS customer_documents (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id  UUID NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
    file_name    TEXT NOT NULL,
    file_url     TEXT NOT NULL,
    file_size    BIGINT NOT NULL,
    content_type TEXT,
    uploaded_by  TEXT,
    created_at   TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_customer_documents_customer ON customer_documents(customer_id);

ALTER TABLE customer_documents ENABLE ROW LEVEL SECURITY;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'customer_documents' AND policyname = 'Allow all'
    ) THEN
        CREATE POLICY "Allow all" ON customer_documents FOR ALL TO anon USING (true) WITH CHECK (true);
    END IF;
END $$;

-- -----------------------------------------------------------
-- 4. BEFORE DELETE trigger: block hard-delete on customers
--    Customers must be soft-cancelled (status='cancelled'), never
--    hard-deleted, to preserve the financial audit trail of their
--    payment ledger.
-- -----------------------------------------------------------
CREATE OR REPLACE FUNCTION prevent_customer_delete()
RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Cannot hard-delete customers (id=%). Use status = ''cancelled'' to soft-cancel instead.', OLD.id;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_prevent_customer_delete ON customers;
CREATE TRIGGER trg_prevent_customer_delete
    BEFORE DELETE ON customers
    FOR EACH ROW EXECUTE FUNCTION prevent_customer_delete();
