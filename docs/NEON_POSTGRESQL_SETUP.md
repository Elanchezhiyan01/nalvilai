# Neon PostgreSQL Setup

## Provider
Neon (Serverless PostgreSQL >= 15.0)

## Database
`neondb`

## Connection & Role Separation

The pipeline enforces strict role isolation across three PostgreSQL roles:

1. **`crop_pipeline_app` (`DATABASE_URL`):** Routine application role used by `load.py` and `db_setup.py`. Has `SELECT` on `public.markets` and `public.schema_migrations`, and `SELECT, INSERT` (append-only) on `public.prices`.
2. **`crop_admin_operator` (`MARKET_ADMIN_DATABASE_URL`):** Administrative role (member of `crop_market_admin`) used by `admin_seed_markets.py`. Has `SELECT, INSERT, UPDATE` on `public.markets` and `SELECT` on `public.prices` and `public.schema_migrations`.
3. **`neondb_owner` (`MIGRATION_DATABASE_URL`):** Migration owner role used exclusively by `migrate.py` (with `MIGRATION_EXPECTED_HOST` host-pinning).

Example placeholders are provided in `.env.example` (using `ep-your-endpoint.aws.neon.tech` and `CHANGE_ME`). Never store `MARKET_ADMIN_DATABASE_URL` or `MIGRATION_DATABASE_URL` in routine CI/pipeline `.env` files.

## Canonical Normalized Schema (`migrations/002_normalize_schema.sql`)

The legacy single-table `prices` prototype has been replaced by a normalized two-table schema with a migration ledger:

- **`public.markets`:**
  - `market_id` (`SERIAL PRIMARY KEY`), `state`, `district`, `market_name`, `market_type` (`Uzhavar Sandhai`, `APMC`, `Regulated Market`, `Other`), `latitude`, `longitude`, `verification_status` (`verified` | `NEEDS_REVIEW`), `source_reference`, `created_at`, `updated_at`.
  - Composite natural key: `UNIQUE (state, district, market_name)`.
  - Coordinate & status checks (`chk_markets_lat_range`, `chk_markets_lon_range`, `chk_markets_coord_pair`, `chk_markets_verified_has_coords`, `chk_markets_needs_review_null_coords`).
  - Role-based protection triggers (`trg_protect_verified_markets`, `trg_protect_verified_markets_truncate`) preventing non-admin roles from modifying or deleting verified markets.
- **`public.prices`:**
  - `price_id` (`BIGSERIAL PRIMARY KEY`), `market_id` (`INTEGER REFERENCES public.markets(market_id) ON DELETE RESTRICT`), `arrival_date` (`DATE`), `commodity`, `variety` (nullable), `grade` (nullable), `min_price` / `max_price` / `modal_price` (`NUMERIC(12, 2)` with strict non-NaN and bounds checks), `unit` (`per_quintal`), `source_batch`, `created_at`.
  - Composite uniqueness: `UNIQUE NULLS NOT DISTINCT (arrival_date, market_id, commodity, variety, grade)`.
  - Indexes on `market_id`, `commodity`, `arrival_date`, `(commodity, arrival_date)`, and `(commodity, arrival_date, market_id)`.
- **`public.schema_migrations`:**
  - Tracks applied migration versions (e.g., `002_normalize_schema`).

## Security

- `.env` is excluded from version control via `.gitignore`; only `.env.example` with placeholders is tracked.
- `load.py` and `admin_seed_markets.py` enforce `sslmode="verify-full"` using `certifi.where()` and verify the connected server hostname and PostgreSQL role privileges before executing queries.
- `migrate.py` and `verify_migration_connection.py` validate `MIGRATION_EXPECTED_HOST` and `neondb_owner` identity before applying or inspecting migrations.
- No credentials, project IDs, or production connection strings should be hardcoded in code, documentation, logs, or test output.
