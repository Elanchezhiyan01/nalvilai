-- Canonical Rollback: 002_rollback.sql
-- Description: Safely reverses migration 002_normalize_schema ONLY when both
--              public.prices and public.markets are verified empty under
--              ACCESS EXCLUSIVE locks. Restores Phase 4 legacy prices schema.

BEGIN;

-- 0. Enforce migration owner identity before acquiring locks or modifying any objects
DO $$
BEGIN
    IF session_user <> 'neondb_owner' OR current_user <> 'neondb_owner' THEN
        RAISE EXCEPTION 'SECURITY ABORT: 002_rollback.sql must execute strictly as neondb_owner (got session_user=%, current_user=%).',
            session_user, current_user;
    END IF;
END $$;

-- 1. Acquire shared transactional advisory lock
SELECT pg_advisory_xact_lock(72683920194857281);

-- 2. Verify migration 002 is recorded in ledger
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM public.schema_migrations WHERE version = '002_normalize_schema'
    ) THEN
        RAISE EXCEPTION 'CANNOT ROLLBACK: Migration 002_normalize_schema is not recorded in public.schema_migrations.';
    END IF;
END $$;

-- 3. Acquire ACCESS EXCLUSIVE locks in approved sequential order (markets -> prices)
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'markets') THEN
        LOCK TABLE public.markets IN ACCESS EXCLUSIVE MODE;
    END IF;
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'prices') THEN
        LOCK TABLE public.prices IN ACCESS EXCLUSIVE MODE;
    END IF;
END $$;

-- 4. Verify zero rows in BOTH prices and markets while locks are held
DO $$
DECLARE
    v_price_count BIGINT := 0;
    v_market_count BIGINT := 0;
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'prices') THEN
        SELECT COUNT(*) INTO v_price_count FROM public.prices;
    END IF;
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'markets') THEN
        SELECT COUNT(*) INTO v_market_count FROM public.markets;
    END IF;

    IF v_price_count > 0 OR v_market_count > 0 THEN
        RAISE EXCEPTION 'CANNOT ROLLBACK: Non-empty tables detected (prices: % rows, markets: % rows). Rollback refused to prevent accidental data loss.',
            v_price_count, v_market_count;
    END IF;
END $$;

-- 5. Clean removal in reverse dependency order (no CASCADE)
DROP TRIGGER IF EXISTS trg_protect_verified_markets_truncate ON public.markets;
DROP TRIGGER IF EXISTS trg_protect_verified_markets ON public.markets;
DROP TABLE IF EXISTS public.prices;
DROP TABLE IF EXISTS public.markets;
DROP FUNCTION IF EXISTS public.protect_verified_markets_truncate();
DROP FUNCTION IF EXISTS public.protect_verified_markets();

-- 6. Restore Phase 4 legacy single-table prices schema
CREATE TABLE public.prices (
    id BIGSERIAL PRIMARY KEY,
    arrival_date DATE NOT NULL,
    state TEXT,
    district TEXT,
    market TEXT NOT NULL,
    commodity TEXT NOT NULL,
    min_price NUMERIC,
    max_price NUMERIC,
    modal_price NUMERIC,
    unit TEXT DEFAULT 'per_quintal',
    distance_km DOUBLE PRECISION,
    net_price NUMERIC,
    pct_change_7d DOUBLE PRECISION,
    UNIQUE(arrival_date, market, commodity)
);

CREATE INDEX idx_prices_commodity ON public.prices(commodity);
CREATE INDEX idx_prices_market ON public.prices(market);
CREATE INDEX idx_prices_arrival_date ON public.prices(arrival_date);

-- 7. Remove migration entry from ledger
DELETE FROM public.schema_migrations WHERE version = '002_normalize_schema';

COMMIT;
