-- ============================================================
-- Migration 036: V Grand 1st Anniversary "Scan - Scratch - Win"
-- ADDITIVE ONLY: one new table, two functions. Safe to re-run
-- (re-running never touches rewards already given out).
--
-- One row per reward: 100 in total. A phone scratching takes one row.
-- Server-side only: RLS with no policy, functions for service_role.
--
-- To wipe TEST entries before the event (never during it):
--   UPDATE vg_scratch_rewards SET device_id = NULL, reserved_at = NULL,
--     name = NULL, phone = NULL, claimed_at = NULL, redeemed_at = NULL;
-- ============================================================

CREATE TABLE IF NOT EXISTS vg_scratch_rewards (
    id          SERIAL PRIMARY KEY,
    kind        TEXT NOT NULL,
    code        TEXT NOT NULL UNIQUE,
    device_id   TEXT UNIQUE,
    reserved_at TIMESTAMPTZ,
    name        TEXT,
    phone       TEXT UNIQUE,
    claimed_at  TIMESTAMPTZ,
    redeemed_at TIMESTAMPTZ
);

ALTER TABLE vg_scratch_rewards ENABLE ROW LEVEL SECURITY;

INSERT INTO vg_scratch_rewards (kind, code)
SELECT k.kind, 'VG-' || upper(substr(md5(gen_random_uuid()::text), 1, 6))
FROM (VALUES
    ('off10', 25), ('mocktail', 20), ('dessert', 20), ('off5', 19),
    ('sundae', 5), ('biryani', 5), ('thumsup', 5), ('family15', 1)
) AS k(kind, qty), generate_series(1, k.qty)
WHERE NOT EXISTS (SELECT 1 FROM vg_scratch_rewards);

-- Give this phone its reward: the same one every time, else a random free one.
-- A reward scratched but not claimed within 30 minutes can go to someone else.
CREATE OR REPLACE FUNCTION vg_scratch_reserve(p_device TEXT)
RETURNS SETOF vg_scratch_rewards LANGUAGE plpgsql AS $$
BEGIN
    RETURN QUERY SELECT * FROM vg_scratch_rewards WHERE device_id = p_device;
    IF FOUND THEN RETURN; END IF;
    BEGIN
        RETURN QUERY
        UPDATE vg_scratch_rewards r SET device_id = p_device, reserved_at = now()
        WHERE r.id = (
            SELECT f.id FROM vg_scratch_rewards f
            WHERE f.claimed_at IS NULL
              AND (f.device_id IS NULL OR f.reserved_at < now() - interval '30 minutes')
            ORDER BY (f.device_id IS NOT NULL), random()
            LIMIT 1 FOR UPDATE SKIP LOCKED)
        RETURNING r.*;
    EXCEPTION WHEN unique_violation THEN   -- same phone, two requests at once
        RETURN QUERY SELECT * FROM vg_scratch_rewards WHERE device_id = p_device;
    END;
END $$;

-- Save the contact details. One reward per mobile number.
CREATE OR REPLACE FUNCTION vg_scratch_claim(p_device TEXT, p_name TEXT, p_phone TEXT)
RETURNS TEXT LANGUAGE plpgsql AS $$
DECLARE r vg_scratch_rewards;
BEGIN
    SELECT * INTO r FROM vg_scratch_rewards WHERE device_id = p_device FOR UPDATE;
    IF NOT FOUND THEN RETURN 'no_reward'; END IF;
    IF r.claimed_at IS NOT NULL THEN RETURN 'ok'; END IF;
    UPDATE vg_scratch_rewards SET name = p_name, phone = p_phone, claimed_at = now() WHERE id = r.id;
    RETURN 'ok';
EXCEPTION WHEN unique_violation THEN
    RETURN 'phone_used';
END $$;

REVOKE ALL ON FUNCTION vg_scratch_reserve(TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION vg_scratch_claim(TEXT, TEXT, TEXT) FROM PUBLIC;
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
        REVOKE ALL ON FUNCTION vg_scratch_reserve(TEXT) FROM anon, authenticated;
        REVOKE ALL ON FUNCTION vg_scratch_claim(TEXT, TEXT, TEXT) FROM anon, authenticated;
        GRANT EXECUTE ON FUNCTION vg_scratch_reserve(TEXT) TO service_role;
        GRANT EXECUTE ON FUNCTION vg_scratch_claim(TEXT, TEXT, TEXT) TO service_role;
    END IF;
END $$;
