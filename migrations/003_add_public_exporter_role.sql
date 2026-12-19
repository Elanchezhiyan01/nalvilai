-- Phase 8H Migration: 003_add_public_exporter_role.sql
-- Description: Creates the least-privilege read-only role `crop_public_exporter`
--              with column-level SELECT grants limited strictly to public
--              export fields on public.markets and public.prices.
--
-- Security design:
--   - NO password or credential is included in this migration. Provision or
--     rotate the login credential out-of-band via the Neon Console / approved
--     secret manager after applying this migration.
--   - NO access to public.schema_migrations.
--   - NO access to sequences (markets_market_id_seq, prices_price_id_seq).
--   - NO INSERT, UPDATE, DELETE, TRUNCATE, CREATE, SUPERUSER, CREATEROLE,
--     CREATEDB, REPLICATION, BYPASSRLS, or unintended role memberships.
--   - Note: `market_id` is granted on public.markets and public.prices strictly
--     as the SQL JOIN key; it is never emitted into exported JSON files.
--   - Internal/operational columns excluded from grants:
--       public.markets: source_reference, created_at, updated_at
--       public.prices:  price_id, source_batch, created_at
--
-- IMPORTANT:
--   - Review and execute manually as the schema owner role inside a single
--     transaction. Do NOT run from routine CI or exporter credentials.
--   - Verify the post-migration checks at the bottom of this file after apply.

-- ============================================================================
-- 1. Create least-privilege login role (no password embedded)
-- ============================================================================
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_catalog.pg_roles
        WHERE rolname = 'crop_public_exporter'
    ) THEN
        CREATE ROLE crop_public_exporter
            LOGIN
            NOINHERIT
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOREPLICATION
            NOBYPASSRLS;
    ELSE
        -- Re-assert least-privilege attributes if the role already exists
        ALTER ROLE crop_public_exporter
            LOGIN
            NOINHERIT
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOREPLICATION
            NOBYPASSRLS;
    END IF;
END
$$;

-- ============================================================================
-- 2. Reset any prior privileges before applying explicit grants
-- ============================================================================
REVOKE ALL ON SCHEMA public FROM crop_public_exporter;
REVOKE ALL ON TABLE public.markets, public.prices, public.schema_migrations FROM crop_public_exporter;
REVOKE ALL ON SEQUENCE public.markets_market_id_seq, public.prices_price_id_seq FROM crop_public_exporter;
REVOKE ALL ON FUNCTION public.protect_verified_markets() FROM crop_public_exporter;
REVOKE ALL ON FUNCTION public.protect_verified_markets_truncate() FROM crop_public_exporter;

-- ============================================================================
-- 3. Schema USAGE (read lookup only; no CREATE)
-- ============================================================================
GRANT USAGE ON SCHEMA public TO crop_public_exporter;

-- ============================================================================
-- 4. Column-level SELECT grants (strict public export allowlist)
-- ============================================================================
-- public.markets: market_id is granted solely for joining public.prices to
-- verified markets; it must NOT be serialized into public JSON output.
GRANT SELECT (
    market_id,
    state,
    district,
    market_name,
    market_type,
    latitude,
    longitude,
    verification_status
) ON TABLE public.markets TO crop_public_exporter;

-- public.prices: market_id is granted solely for the JOIN to public.markets;
-- price_id, source_batch, and created_at are intentionally excluded.
GRANT SELECT (
    market_id,
    arrival_date,
    commodity,
    variety,
    grade,
    min_price,
    max_price,
    modal_price,
    unit
) ON TABLE public.prices TO crop_public_exporter;

-- ============================================================================
-- 5. Safe post-migration verification queries (read-only)
-- ============================================================================
-- Run these queries after applying the migration to confirm least-privilege
-- attributes, absence of memberships, absence of table/sequence/migration
-- access, and exact column-level SELECT grants.

-- 5a. Role attributes (expect all privilege flags = false, rolcanlogin = true)
SELECT
    rolname,
    rolcanlogin,
    rolinherit,
    rolsuper,
    rolcreatedb,
    rolcreaterole,
    rolreplication,
    rolbypassrls
FROM pg_catalog.pg_roles
WHERE rolname = 'crop_public_exporter';

-- 5b. Role memberships (expect 0 rows)
SELECT
    r.rolname AS member_role,
    g.rolname AS granted_role,
    m.admin_option
FROM pg_catalog.pg_auth_members m
JOIN pg_catalog.pg_roles r ON r.oid = m.member
JOIN pg_catalog.pg_roles g ON g.oid = m.roleid
WHERE r.rolname = 'crop_public_exporter';

-- 5c. Column-level grants (expect only the 8 markets cols + 9 prices cols, SELECT only)
SELECT
    table_schema,
    table_name,
    column_name,
    privilege_type
FROM information_schema.role_column_grants
WHERE grantee = 'crop_public_exporter'
  AND table_schema = 'public'
ORDER BY table_name, column_name, privilege_type;

-- 5d. Table-level grants (expect 0 rows, including no access to schema_migrations)
SELECT
    table_schema,
    table_name,
    privilege_type
FROM information_schema.role_table_grants
WHERE grantee = 'crop_public_exporter'
  AND table_schema = 'public'
ORDER BY table_name, privilege_type;

-- 5e. Sequence USAGE grants (expect 0 rows; SELECT/UPDATE are checked in 5f)
SELECT
    object_schema,
    object_name,
    privilege_type
FROM information_schema.role_usage_grants
WHERE grantee = 'crop_public_exporter'
  AND object_schema = 'public'
  AND object_type = 'SEQUENCE'
ORDER BY object_name, privilege_type;

-- 5f. Confirm zero access to forbidden tables and sequences via catalog checks
SELECT
    has_schema_privilege('crop_public_exporter', 'public', 'USAGE') AS has_public_usage,
    has_schema_privilege('crop_public_exporter', 'public', 'CREATE') AS has_public_create,
    has_table_privilege('crop_public_exporter', 'public.schema_migrations', 'SELECT') AS has_schema_migrations_select,
    has_sequence_privilege('crop_public_exporter', 'public.markets_market_id_seq', 'USAGE') AS has_markets_seq_usage,
    has_sequence_privilege('crop_public_exporter', 'public.markets_market_id_seq', 'SELECT') AS has_markets_seq_select,
    has_sequence_privilege('crop_public_exporter', 'public.markets_market_id_seq', 'UPDATE') AS has_markets_seq_update,
    has_sequence_privilege('crop_public_exporter', 'public.prices_price_id_seq', 'USAGE') AS has_prices_seq_usage,
    has_sequence_privilege('crop_public_exporter', 'public.prices_price_id_seq', 'SELECT') AS has_prices_seq_select,
    has_sequence_privilege('crop_public_exporter', 'public.prices_price_id_seq', 'UPDATE') AS has_prices_seq_update,
    has_column_privilege('crop_public_exporter', 'public.markets', 'source_reference', 'SELECT') AS has_markets_source_ref,
    has_column_privilege('crop_public_exporter', 'public.markets', 'created_at', 'SELECT') AS has_markets_created_at,
    has_column_privilege('crop_public_exporter', 'public.markets', 'updated_at', 'SELECT') AS has_markets_updated_at,
    has_column_privilege('crop_public_exporter', 'public.prices', 'price_id', 'SELECT') AS has_prices_id,
    has_column_privilege('crop_public_exporter', 'public.prices', 'source_batch', 'SELECT') AS has_prices_source_batch,
    has_column_privilege('crop_public_exporter', 'public.prices', 'created_at', 'SELECT') AS has_prices_created_at;
