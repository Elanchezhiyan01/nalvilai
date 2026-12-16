-- Canonical Migration: 002_normalize_schema.sql
-- Description: Creates normalized public.markets and public.prices tables with
--              composite natural keys, strict numeric NaN defenses, role-based
--              INSERT/UPDATE/DELETE/TRUNCATE triggers, and least-privilege ACLs.
-- Target: PostgreSQL 18.x (Neon)
-- Executed atomically inside migrate.py after pre-flight validation and locks.

-- ============================================================================
-- 1. Normalized Markets Reference Table
-- ============================================================================
CREATE TABLE public.markets (
    market_id SERIAL PRIMARY KEY,
    state TEXT NOT NULL CHECK (LENGTH(TRIM(state)) > 0),
    district TEXT NOT NULL CHECK (LENGTH(TRIM(district)) > 0),
    market_name TEXT NOT NULL CHECK (LENGTH(TRIM(market_name)) > 0),
    market_type TEXT CHECK (
        market_type IS NULL OR market_type IN ('Uzhavar Sandhai', 'APMC', 'Regulated Market', 'Other')
    ),
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    verification_status TEXT NOT NULL CHECK (verification_status IN ('verified', 'NEEDS_REVIEW')),
    source_reference TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- Multi-state composite natural key preventing nationwide naming collisions
    CONSTRAINT uq_markets_natural_key UNIQUE (state, district, market_name),

    -- Geographic boundary constraints (WGS84 valid ranges)
    CONSTRAINT chk_markets_lat_range CHECK (latitude IS NULL OR (latitude BETWEEN -90.0 AND 90.0)),
    CONSTRAINT chk_markets_lon_range CHECK (longitude IS NULL OR (longitude BETWEEN -180.0 AND 180.0)),

    -- Coordinate completeness (both populated or both NULL)
    CONSTRAINT chk_markets_coord_pair CHECK (
        (latitude IS NULL AND longitude IS NULL) OR
        (latitude IS NOT NULL AND longitude IS NOT NULL)
    ),

    -- Verification status and coordinate consistency
    CONSTRAINT chk_markets_verified_has_coords CHECK (
        verification_status != 'verified' OR (latitude IS NOT NULL AND longitude IS NOT NULL)
    ),
    CONSTRAINT chk_markets_needs_review_null_coords CHECK (
        verification_status != 'NEEDS_REVIEW' OR (latitude IS NULL AND longitude IS NULL)
    )
);

CREATE INDEX idx_markets_state_district ON public.markets(state, district);
CREATE INDEX idx_markets_status ON public.markets(verification_status);
CREATE INDEX idx_markets_coordinates ON public.markets(latitude, longitude) WHERE latitude IS NOT NULL;

-- ============================================================================
-- 2. Role-Based Trigger Protection for Verified Markets
-- ============================================================================
CREATE FUNCTION public.protect_verified_markets()
RETURNS TRIGGER AS $$
DECLARE
    v_is_admin BOOLEAN := FALSE;
BEGIN
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'crop_market_admin') THEN
        v_is_admin := pg_has_role(session_user, 'crop_market_admin', 'USAGE')
                      AND pg_has_role(current_user, 'crop_market_admin', 'USAGE');
    END IF;

    -- INSERT enforcement: Routine roles cannot register verified markets
    IF TG_OP = 'INSERT' THEN
        IF NEW.verification_status = 'verified' AND NOT v_is_admin THEN
            RAISE EXCEPTION 'Unauthorized INSERT of verified market "%" by authenticated role "%". Only crop_market_admin may register verified markets.',
                NEW.market_name, session_user;
        END IF;
        RETURN NEW;
    END IF;

    -- DELETE enforcement: Routine roles cannot delete verified markets
    IF TG_OP = 'DELETE' THEN
        IF OLD.verification_status = 'verified' AND NOT v_is_admin THEN
            RAISE EXCEPTION 'Unauthorized DELETE of verified market "%" (market_id=%). Authenticated role "%" lacks crop_market_admin.',
                OLD.market_name, OLD.market_id, session_user;
        END IF;
        RETURN OLD;
    END IF;

    -- UPDATE enforcement: Blocks NEEDS_REVIEW -> verified promotions & verified market edits
    IF TG_OP = 'UPDATE' THEN
        IF OLD.verification_status = 'NEEDS_REVIEW' AND NEW.verification_status = 'verified' AND NOT v_is_admin THEN
            RAISE EXCEPTION 'Unauthorized promotion of market "%" (market_id=%) from NEEDS_REVIEW to verified. Role "%" lacks crop_market_admin.',
                OLD.market_name, OLD.market_id, session_user;
        END IF;

        IF OLD.verification_status = 'verified' AND NOT v_is_admin THEN
            IF NEW.verification_status IS DISTINCT FROM 'verified' THEN
                RAISE EXCEPTION 'Unauthorized status change of verified market "%" (market_id=%) to "%". Role "%" lacks crop_market_admin.',
                    OLD.market_name, OLD.market_id, NEW.verification_status, session_user;
            END IF;
            IF NEW.latitude IS DISTINCT FROM OLD.latitude OR NEW.longitude IS DISTINCT FROM OLD.longitude THEN
                RAISE EXCEPTION 'Unauthorized coordinate modification for verified market "%" (market_id=%). Role "%" lacks crop_market_admin.',
                    OLD.market_name, OLD.market_id, session_user;
            END IF;
            IF NEW.source_reference IS DISTINCT FROM OLD.source_reference THEN
                RAISE EXCEPTION 'Unauthorized source_reference modification for verified market "%" (market_id=%). Role "%" lacks crop_market_admin.',
                    OLD.market_name, OLD.market_id, session_user;
            END IF;
            IF NEW.state IS DISTINCT FROM OLD.state
               OR NEW.district IS DISTINCT FROM OLD.district
               OR NEW.market_name IS DISTINCT FROM OLD.market_name THEN
                RAISE EXCEPTION 'Unauthorized identity alteration for verified market "%" (market_id=%). Role "%" lacks crop_market_admin.',
                    OLD.market_name, OLD.market_id, session_user;
            END IF;
        END IF;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE FUNCTION public.protect_verified_markets_truncate()
RETURNS TRIGGER AS $$
DECLARE
    v_is_admin BOOLEAN := FALSE;
BEGIN
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'crop_market_admin') THEN
        v_is_admin := pg_has_role(session_user, 'crop_market_admin', 'USAGE')
                      AND pg_has_role(current_user, 'crop_market_admin', 'USAGE');
    END IF;

    IF NOT v_is_admin THEN
        RAISE EXCEPTION 'Unauthorized TRUNCATE on public.markets by role "%". Only crop_market_admin may truncate markets.',
            session_user;
    END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_protect_verified_markets
BEFORE INSERT OR UPDATE OR DELETE ON public.markets
FOR EACH ROW EXECUTE FUNCTION public.protect_verified_markets();

CREATE TRIGGER trg_protect_verified_markets_truncate
BEFORE TRUNCATE ON public.markets
FOR EACH STATEMENT EXECUTE FUNCTION public.protect_verified_markets_truncate();

-- ============================================================================
-- 3. Normalized Price Observations Table
-- ============================================================================
CREATE TABLE public.prices (
    price_id BIGSERIAL PRIMARY KEY,
    market_id INTEGER NOT NULL REFERENCES public.markets(market_id) ON DELETE RESTRICT,
    arrival_date DATE NOT NULL,
    commodity TEXT NOT NULL CHECK (LENGTH(TRIM(commodity)) > 0),
    variety TEXT,     -- Genuinely Nullable: No synthetic defaults
    grade TEXT,       -- Genuinely Nullable: No synthetic defaults

    -- Monetary constraints strictly preventing PostgreSQL 'NaN'::numeric
    min_price NUMERIC(12, 2) CHECK (
        min_price IS NULL OR (min_price >= 0 AND min_price != 'NaN'::numeric)
    ),
    max_price NUMERIC(12, 2) CHECK (
        max_price IS NULL OR (max_price >= 0 AND max_price != 'NaN'::numeric)
    ),
    modal_price NUMERIC(12, 2) NOT NULL CHECK (
        modal_price > 0 AND modal_price != 'NaN'::numeric
    ),

    unit TEXT NOT NULL DEFAULT 'per_quintal',
    source_batch TEXT NOT NULL CHECK (LENGTH(TRIM(source_batch)) > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- Price bounds consistency
    CONSTRAINT chk_prices_min_max CHECK (
        min_price IS NULL OR max_price IS NULL OR min_price <= max_price
    ),
    CONSTRAINT chk_prices_modal_bounds CHECK (
        (min_price IS NULL OR modal_price >= min_price) AND
        (max_price IS NULL OR modal_price <= max_price)
    ),

    -- Safe composite uniqueness distinguishing distinct varieties & grades
    CONSTRAINT uq_prices_observation UNIQUE NULLS NOT DISTINCT (
        arrival_date, market_id, commodity, variety, grade
    )
);

CREATE INDEX idx_prices_market_id ON public.prices(market_id);
CREATE INDEX idx_prices_commodity ON public.prices(commodity);
CREATE INDEX idx_prices_arrival_date ON public.prices(arrival_date);
CREATE INDEX idx_prices_commodity_date ON public.prices(commodity, arrival_date);
CREATE INDEX idx_prices_composite_search ON public.prices(commodity, arrival_date, market_id);

-- ============================================================================
-- 4. Targeted Least-Privilege Grants and Revocations
-- ============================================================================
REVOKE ALL ON TABLE public.markets, public.prices, public.schema_migrations FROM PUBLIC;
REVOKE ALL ON SEQUENCE public.markets_market_id_seq, public.prices_price_id_seq FROM PUBLIC;
REVOKE ALL ON FUNCTION public.protect_verified_markets() FROM PUBLIC;
REVOKE ALL ON FUNCTION public.protect_verified_markets_truncate() FROM PUBLIC;

-- Routine application role (crop_pipeline_app):
-- Read-only on markets & schema_migrations; append-only (SELECT + INSERT) on prices
REVOKE ALL ON TABLE public.markets, public.prices, public.schema_migrations FROM crop_pipeline_app;
REVOKE ALL ON SEQUENCE public.markets_market_id_seq, public.prices_price_id_seq FROM crop_pipeline_app;

GRANT SELECT ON TABLE public.markets TO crop_pipeline_app;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLE public.markets FROM crop_pipeline_app;
REVOKE USAGE, SELECT, UPDATE ON SEQUENCE public.markets_market_id_seq FROM crop_pipeline_app;

GRANT SELECT, INSERT ON TABLE public.prices TO crop_pipeline_app;
REVOKE UPDATE, DELETE, TRUNCATE ON TABLE public.prices FROM crop_pipeline_app;
GRANT USAGE, SELECT ON SEQUENCE public.prices_price_id_seq TO crop_pipeline_app;

GRANT SELECT ON TABLE public.schema_migrations TO crop_pipeline_app;

-- Administrative correction capability role (crop_market_admin):
-- SELECT, INSERT, UPDATE on markets; SELECT only on prices & schema_migrations.
-- No routine DELETE or TRUNCATE; no price INSERT or UPDATE.
-- crop_admin_operator inherits these permissions via crop_market_admin membership.
REVOKE ALL ON TABLE public.markets, public.prices, public.schema_migrations FROM crop_market_admin, crop_admin_operator;
REVOKE ALL ON SEQUENCE public.markets_market_id_seq, public.prices_price_id_seq FROM crop_market_admin, crop_admin_operator;

GRANT SELECT, INSERT, UPDATE ON TABLE public.markets TO crop_market_admin;
REVOKE DELETE, TRUNCATE ON TABLE public.markets FROM crop_market_admin;
GRANT USAGE, SELECT ON SEQUENCE public.markets_market_id_seq TO crop_market_admin;

GRANT SELECT ON TABLE public.prices TO crop_market_admin;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLE public.prices FROM crop_market_admin;
REVOKE USAGE, SELECT, UPDATE ON SEQUENCE public.prices_price_id_seq FROM crop_market_admin;

GRANT SELECT ON TABLE public.schema_migrations TO crop_market_admin;
