# Tamil Nadu Crop Price Transparency Pipeline

Backend ETL and static public-data publishing pipeline for the **Tamil Nadu Crop Price Transparency** project (`Elanchezhiyan01/tamil-nadu-crop-price`). It collects agricultural mandi prices from India's official data.gov.in / AGMARKNET API, validates and quarantines unmapped or unverified records, loads verified price observations into a normalized Neon PostgreSQL database under least-privilege role controls, and exports sanitized, deterministic JSON snapshots for downstream static web consumption.

> [!IMPORTANT]
> **Historical Arrival Dates vs. Live Prices:** All price rows carry an `arrival_date` reported by AGMARKNET (`YYYY-MM-DD`). Exported snapshots reflect the latest ingested `arrival_date` (currently `2026-12-22`), **not** real-time or live market quotes. Downstream frontends must display `latest_arrival_date` and freshness metadata (`days_since_latest`) prominently.

---

## 1. Project Overview

The pipeline implements a production-oriented, security-hardened data backend covering:

- **Version 1 Scope:** Tamil Nadu (`210` registered markets across `36` districts: `206` `verified` with WGS84 coordinates and `4` `NEEDS_REVIEW` with `NULL` coordinates).
- **Multi-State Ready Schema:** `public.markets` uses a composite natural key `(state, district, market_name)` so additional Indian states can be added without market-name collisions.
- **Zero Direct Database Exposure:** Downstream applications consume static, sanitized JSON artifacts (`manifest.json`, `markets.json`, `prices_latest.json`) produced by a read-only PostgreSQL exporter role.

## 2. Problem Statement and Objectives

Agricultural wholesale prices published through AGMARKNET vary in spelling, formatting, completeness, and reporting timeliness across markets and districts. Farmers and transparency tools need reliable, coordinate-mapped market prices without exposing database credentials or silently displaying stale, duplicate, or unverified records.

**Objectives:**

1. Extract complete, paginated state-level price batches from AGMARKNET with strict response validation, retry/backoff handling, and secret redaction.
2. Normalize text, prices, and dates deterministically while preserving raw source lineage and quarantining unresolved or excluded markets instead of silently dropping rows.
3. Enforce strict database integrity (`NUMERIC(12,2)` non-NaN price bounds, composite natural keys, foreign keys, and `UNIQUE NULLS NOT DISTINCT`) and role-based protection triggers.
4. Require dry-run validation, explicit confirmation text, and GitHub environment approval before writing to production Neon PostgreSQL.
5. Publish sanitized, checksummed public JSON snapshots using a separate column-level read-only database role so no frontend ever connects to PostgreSQL.

## 3. Features

- **Hardened API Extraction (`extract.py`):** Batch-isolated raw JSON output, atomic file writes, exponential backoff with `Retry-After` handling, HTTP 200 pagination payload validation (`status`, `total`, `count`, `offset`, `limit`), anomaly retries, batch-ID path-traversal validation, and raw/URL-encoded API key redaction.
- **Deterministic Transformation & Quarantine (`transform.py`):** Whitespace and title-case normalization, `DD/MM/YYYY` arrival-date parsing, exact deduplication, explicit market mapping via approved Scenario A V2 rules (`data/mappings/tamil_nadu_20261209_refresh_01_scenario_a_v2.json`), normalization collision gate, header-only empty quarantine CSV handling, and SHA-256 stamping of processed, quarantine, and mapping files.
- **Fail-Closed Transactional Loader (`load.py`):** In-memory pre-validation of all rows (including context-independent `Decimal` inspection for `NUMERIC(12,2)`), manifest completeness and SHA-256 verification, role privilege auditing, advisory locking (`pg_advisory_xact_lock`), read-only market verification, idempotent `INSERT ... ON CONFLICT DO NOTHING`, and default dry-run (`force_rollback=True`) unless `--commit` is passed.
- **Role-Protected Normalized Schema (`migrations/`):** Atomic migration runner (`migrate.py`) with advisory locks, catalog pre-flight checks, PostgreSQL >= 15 verification, and rollback guard (`migrations/002_rollback.sql`). Separate manual least-privilege SQL (`migrations/003_add_public_exporter_role.sql`) provisions the read-only exporter role.
- **Administrative Market Seeding (`admin_seed_markets.py`):** Idempotent registration for the `210` Tamil Nadu markets in `data/market_coordinates.json` (`177` Uzhavar Sandhai, `33` APMC) with immutability guards protecting already-verified markets, defaulting to dry-run.
- **Sanitized Public JSON Exporter (`export_public_json.py`):** Connects read-only as `crop_public_exporter`, enforces `sslmode=verify-full` with `certifi` and host pinning, exports only allowlisted columns for verified markets with valid coordinates, verifies SHA-256 hashes, byte sizes, counts, referential integrity, and absence of forbidden internal fields, and atomically publishes `manifest.json`, `markets.json`, and `prices_latest.json`.
- **Standalone CSV Enrichment (`enrich.py`):** Optional Haversine distance, illustrative transport-adjusted net price, and 7-observation percentage change calculations on local CSV inputs (not part of the automated ETL or export workflow).
- **CI/CD Safety Workflow (`.github/workflows/etl_and_export.yml`):** Manual `workflow_dispatch` pipeline with CI-safe unit tests, extraction and transformation reconciliation, rollback-guaranteed dry-run, approval-gated production commit, sensitive-token scan, and public JSON artifact upload.

## 4. Architecture

```mermaid
flowchart TD
    A["AGMARKNET API (data.gov.in)"] --> B["Extraction (extract.py)"]
    B --> C["Transformation (transform.py)"]
    C --> D["Validation & Quarantine (Manifest + SHA-256 + Collision Gate)"]
    D --> E["Dry-Run Load (load.py, force_rollback=True)"]
    E --> F["Manual Production Approval (COMMIT_PRODUCTION + production-load env)"]
    F --> G["Neon PostgreSQL (public.markets + public.prices)"]
    G --> H["Read-Only Public JSON Exporter (export_public_json.py)"]
    H --> I["Public JSON Artifact (manifest.json, markets.json, prices_latest.json)"]
    I --> J["External Frontend (Static JSON Only - No DB Access)"]
```

**Data-access boundary:** `extract.py`, `transform.py`, `load.py`, and `export_public_json.py` are the four scripts executed by the manual GitHub Actions workflow (`workflow_dispatch`). The frontend consumes sanitized static JSON snapshots (`manifest.json`, `markets.json`, `prices_latest.json`) and must **never** connect directly to Neon PostgreSQL or receive database or API credentials.

## 5. Technology Stack

| Layer | Technology / Version |
| :--- | :--- |
| Language | Python `3.13` (pinned in GitHub Actions) |
| HTTP & Config | `requests==2.32.3`, `python-dotenv==1.0.1`, `certifi==2026.6.17` |
| Data Processing | `pandas==2.3.3`, `numpy==2.3.5` |
| Database | Neon PostgreSQL (`neondb`, server >= `15.0` required; `002_normalize_schema.sql` targets PostgreSQL `18.x`) |
| Database Driver | `psycopg[binary]==3.3.4` (psycopg v3) |
| Testing | `pytest==9.1.1` (CI-safe mocked DB, mocked HTTP, and `tmp_path` tests) |
| CI/CD | GitHub Actions (`ubuntu-latest`, `workflow_dispatch`) |
| Planned Consumer | External static web frontend (e.g., React/Vite on GitHub Pages) consuming exported JSON snapshots |

## 6. Data Source

- **Provider:** Ministry of Agriculture and Farmers Welfare (AGMARKNET) via [data.gov.in](https://data.gov.in)
- **Dataset:** Current Daily Price of Various Commodities from Various Markets (Mandi)
- **Resource ID:** `9ef84268-d588-465a-a308-a864a43d0070`
- **Endpoint:** `https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070`
- **Authentication:** `api-key` query parameter loaded from `AGMARKNET_API_KEY` (never hardcoded or logged).
- **State Filter in Code:** `filters[state.keyword]` (defaulting to `"Tamil Nadu"` in `extract.extract_batch()` and workflow inputs).
- **Pagination & Rate Control:**
  - `extract.extract_batch()` defaults to `batch_size=50`; GitHub Actions invokes it with `batch_size=100`.
  - `REQUEST_DELAY_SECONDS = 5`, `REQUEST_TIMEOUT_SECONDS = 30`, `MAX_RETRIES = 5` (exponential backoff capped at `60` seconds, respecting integer `Retry-After` headers on HTTP `429`), and `MAX_PAGE_ANOMALY_RETRIES = 2` (backoff `2s`, `4s`) for malformed/inconsistent HTTP `200` pagination payloads.
- **API Fields Consumed:** `state`, `district`, `market`, `commodity`, `variety` (optional), `grade` (optional), `arrival_date` (`DD/MM/YYYY`), `min_price`, `max_price`, `modal_price`.

## 7. Database Schema Overview

Canonical schema is defined in [`migrations/002_normalize_schema.sql`](migrations/002_normalize_schema.sql) and [`migrations/003_add_public_exporter_role.sql`](migrations/003_add_public_exporter_role.sql).

### Tables

| Table | Purpose | Key Constraints & Indexes |
| :--- | :--- | :--- |
| `public.markets` | Master market reference (`210` TN rows: `206` `verified`, `4` `NEEDS_REVIEW`) | `market_id` (`SERIAL PK`); `UNIQUE (state, district, market_name)`; WGS84 lat/lon range checks; coordinate pair completeness check; `verified` must have coordinates; `NEEDS_REVIEW` must have `NULL` coordinates; `market_type` allowlist (`Uzhavar Sandhai`, `APMC`, `Regulated Market`, `Other`); indexes on `(state, district)`, `verification_status`, and partial `(latitude, longitude)`. |
| `public.prices` | Normalized historical price observations (`12,210` rows after Run #6) | `price_id` (`BIGSERIAL PK`); `market_id` FK -> `public.markets(market_id) ON DELETE RESTRICT`; nullable `variety` and `grade`; `min_price`, `max_price`, `modal_price` as `NUMERIC(12,2)` with strict non-`NaN` checks (`min >= 0`, `max >= 0`, `modal > 0`, `min <= max`, `min <= modal <= max`); `unit` default `'per_quintal'`; `source_batch` NOT NULL; `UNIQUE NULLS NOT DISTINCT (arrival_date, market_id, commodity, variety, grade)`; indexes on `market_id`, `commodity`, `arrival_date`, `(commodity, arrival_date)`, and `(commodity, arrival_date, market_id)`. |
| `public.schema_migrations` | Tracks migrations applied via `migrate.py` | `version` (`VARCHAR(50) PK`), `applied_at` (`TIMESTAMPTZ`), `description` (`TEXT`). |

### Database Roles & Least-Privilege Matrix

| Role | Env Variable | Privileges | Purpose |
| :--- | :--- | :--- | :--- |
| `neondb_owner` | `MIGRATION_DATABASE_URL` | Schema owner (DDL & migrations only; blocked from `crop_market_admin` USAGE/SET by `migrate.py`) | Runs `migrate.py` and `verify_migration_connection.py`; manually applies `003_add_public_exporter_role.sql`. |
| `crop_market_admin` | *(nologin capability role)* | `SELECT, INSERT, UPDATE` on `public.markets`; `SELECT` on `public.prices`, `public.schema_migrations`; `USAGE, SELECT` on `markets_market_id_seq` | Protects verified markets via triggers (`trg_protect_verified_markets`, `trg_protect_verified_markets_truncate`). |
| `crop_admin_operator` | `MARKET_ADMIN_DATABASE_URL` | Login member of `crop_market_admin` | Runs `admin_seed_markets.py` for administrative market registration. |
| `crop_pipeline_app` | `DATABASE_URL` | `SELECT` on `public.markets`, `public.schema_migrations`; `SELECT, INSERT` (append-only) on `public.prices`; `USAGE, SELECT` on `prices_price_id_seq` | Runs `load.py` and `db_setup.py`. Cannot alter markets or update/delete/truncate prices. |
| `crop_public_exporter` | `EXPORT_DATABASE_URL` | `USAGE` on `public`; column-level `SELECT` only on `public.markets` (8 cols incl. join-only `market_id` & `verification_status`) and `public.prices` (9 cols incl. join-only `market_id`). Zero access to `schema_migrations`, sequences, `source_reference`, `source_batch`, `price_id`, `created_at`, `updated_at`, or any write privileges. | Runs `export_public_json.py`. |

> **Rollback guard:** [`migrations/002_rollback.sql`](migrations/002_rollback.sql) enforces `neondb_owner` identity, acquires the shared advisory lock and `ACCESS EXCLUSIVE` locks, and **aborts** if `public.markets` or `public.prices` contains any rows.

## 8. ETL Workflow

1. **Extraction (`extract.extract_batch`):**
   - Validates `batch_id` (`^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`, no path traversal) and refuses to overwrite an existing batch directory or manifest.
   - Fetches all pages sequentially into `data/raw/<batch_id>/offset_<NNNNN>.json` and writes `data/manifests/<batch_id>.json` atomically.
   - Validates every HTTP `200` page payload (`records` list, `status == "ok"` when present, consistent positive `total`, matching `count`, echoed `offset`, echoed `limit`).
   - Marks `complete: true` only if `fetched_records == api_total` (when `max_records` is `None`).
2. **Transformation & Quarantine (`transform.py`):**
   - Requires `complete == true` and matching `batch_id` in the manifest; refuses to overwrite existing output/quarantine files or legacy `data/processed_prices.csv`.
   - Applies the approved mapping file (`data/mappings/tamil_nadu_20261209_refresh_01_scenario_a_v2.json`, Scenario A V2: `164` accepted source keys = `126` `EXACT_MATCH` + `38` `VERIFIED_SPELLING_VARIANT`; `30` excluded keys = `20` `NEEDS_REVIEW`, `8` `UNMATCHED`, `2` `ADMIN_BOUNDARY_EXCLUDED`), splitting mapped rows from quarantined rows first.
   - Quarantines unmapped/excluded rows into `<batch_id>_unresolved.csv` with `batch_id` and `quarantine_reason` (writing a header-only CSV when zero rows are quarantined).
   - Preserves original `source_state`, `source_district`, `source_market`, `source_commodity`, and `source_variety` columns alongside normalized target fields.
   - Cleans mapped rows via `clean_data()`: removes exact duplicates, coerces prices, drops missing/`<= 0` `modal_price`, collapses internal whitespace on `commodity`/`variety`, strips and title-cases `commodity`/`market`/`state`/`district`, parses `arrival_date` (`DD/MM/YYYY` with `dayfirst=True` -> `YYYY-MM-DD`), and drops invalid dates.
   - Fails on any **normalization collision** on `(arrival_date, target_market_id, commodity, variety, grade)`.
   - Stamps `processed_file_sha256`, `quarantine_file_sha256`, `mapping_file_sha256`, reconciliation counts, and `transformation_complete: true` into the manifest.
3. **Loading (`load.py`):**
   - Pre-validates all CSV rows in memory before opening a database transaction (rejects `bool`, `NaN`, `Infinity`, precision beyond `NUMERIC(12,2)`, price-bound violations, duplicate composite keys, missing fields, or mismatched `batch_id`).
   - Requires `--manifest` for every batch other than the legacy `tamil_nadu_20260910_baseline`; verifies matching `batch_id`, `complete == true`, `transformation_complete == true`, `fetched_records == api_total`, row count, and SHA-256 hash.
   - Authenticates strictly as `crop_pipeline_app` against `neondb`, acquires advisory lock `72683920194857281`, locks `public.markets` (`ACCESS SHARE`) and `public.prices` (`ROW EXCLUSIVE`), verifies every `target_market_id` matches `(state, district, market_name)`, is `verified`, and has non-null coordinates.
   - Executes `executemany` with `INSERT ... ON CONFLICT (arrival_date, market_id, commodity, variety, grade) DO NOTHING` (`returning=False`).
   - Defaults to **dry-run** (`force_rollback=True`); only `--commit` persists rows. Always verifies final counts on a separate connection.
4. **Public JSON Export (`export_public_json.py`):**
   - Opens a `read_only = True` transaction with `force_rollback=True`, verifies connected host, `neondb`, `transaction_read_only = 'on'`, exact role `crop_public_exporter`, and zero elevated privileges or role memberships.
   - Exports verified markets with valid WGS84 coordinates, aggregate price stats (`MIN`/`MAX`/`COUNT` joined to verified markets), and latest-date prices (`arrival_date = max_arrival_date`).
   - Writes deterministic UTF-8 JSON (`sort_keys=True`, `allow_nan=False`, `indent=2`) to a temporary staging directory, validates checksums, byte lengths, record counts, unique `market_key`s, referential integrity, date consistency, and absence of forbidden keys, then atomically swaps into `--output-dir` (default `build/data`).

## 9. Public JSON Contract and Artifact Structure

Each export produces exactly three files under `build/data/` (uploaded in GitHub Actions as artifact `public-json-snapshot-<batch_id>`, retained for `30` days). All files declare `"schema_version": "1.0"`.

| File | Purpose | Top-Level Fields |
| :--- | :--- | :--- |
| `manifest.json` | Integrity, counts, date range, and freshness metadata | `schema_version`, `generated_at` (UTC ISO-8601), `counts` (`markets`, `prices_total`, `prices_latest`), `date_range` (`min_arrival_date`, `max_arrival_date`, `latest_arrival_date`), `freshness` (`reference_date`, `latest_arrival_date`, `days_since_latest`, `is_empty`), `files` (per-file `sha256`, `bytes`, `record_count`) |
| `markets.json` | Public catalog of verified markets with valid coordinates | `schema_version`, `record_count`, `markets[]` |
| `prices_latest.json` | Price rows strictly for `latest_arrival_date` joined to verified markets | `schema_version`, `arrival_date`, `record_count`, `prices[]` |

**Record shapes (verified from `export_public_json.py` and local snapshot):**

- **`markets[]` entry:** `market_key` (deterministic slug `<state>--<district>--<market_name>`), `state`, `district`, `market_name`, `market_type` (`string | null`), `latitude`, `longitude`.
- **`prices[]` entry:** `market_key`, `state`, `district`, `market_name`, `arrival_date` (`YYYY-MM-DD`), `commodity`, `variety` (`string | null`), `grade` (`string | null`), `min_price` (`number | null`), `max_price` (`number | null`), `modal_price` (`number`), `unit` (`string`, currently defaulted to `"per_quintal"` by schema).

**Explicitly excluded internal/sensitive fields** (enforced by `FORBIDDEN_EXPORT_FIELDS` in `export_public_json.py`): `market_id`, `price_id`, `source_reference`, `source_batch`, `created_at`, `updated_at`, `verification_status`, `database_url`, `password`, `secret`, `token`.

**Latest documented production snapshot (Run #6 — previously verified execution evidence):**

- `manifest.json` (total production price records: `12,210`; latest arrival date: `2026-12-22`)
- `markets.json`: `206` records
- `prices_latest.json`: `6,283` records

> **Note:** Checksums and byte counts for the Run #6 snapshot are generated dynamically inside the GitHub Actions artifact; local Git-ignored `build/data/` on this workspace still holds the earlier `2026-12-09` export (`5,927` prices) generated before Run #6.

## 10. Installation and Local Setup

**Prerequisites:** Python `3.13+` and `pip`.

```bash
# Clone the repository
git clone https://github.com/Elanchezhiyan01/tamil-nadu-crop-price.git
cd tamil-nadu-crop-price

# Create and activate a virtual environment (recommended)
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux/macOS:        source .venv/bin/activate

# Install runtime and test dependencies
pip install -r requirements-dev.txt

# Create local environment file from template (never commit .env)
# Windows PowerShell: Copy-Item .env.example .env
# Linux/macOS:        cp .env.example .env
```

For runtime-only environments (no pytest), install `pip install -r requirements.txt`.

## 11. Environment Variable Names

See [`.env.example`](.env.example) for placeholder format. **Never commit `.env` or place real values in documentation, code, or logs.**

| Variable | Used By | Purpose | Routine CI? |
| :--- | :--- | :--- | :--- |
| `AGMARKNET_API_KEY` | `extract.py` | data.gov.in / AGMARKNET API key | Yes (GitHub Actions secret) |
| `DATABASE_URL` | `load.py`, `db_setup.py` | PostgreSQL URL for `crop_pipeline_app` (`sslmode=verify-full`) | Yes (GitHub Actions secret) |
| `EXPORT_DATABASE_URL` | `export_public_json.py` | PostgreSQL URL for read-only `crop_public_exporter` (`sslmode=verify-full`) | Yes (GitHub Actions secret) |
| `EXPORT_EXPECTED_HOST` | `export_public_json.py` | Expected Neon hostname for exporter host-pinning (non-secret; stored as Actions secret in workflow) | Yes (GitHub Actions secret) |
| `MARKET_ADMIN_DATABASE_URL` | `admin_seed_markets.py` | PostgreSQL URL for `crop_admin_operator` (`sslmode=verify-full`) | **No** (admin only) |
| `MIGRATION_DATABASE_URL` | `migrate.py` | PostgreSQL URL for `neondb_owner` (`.env.example` placeholder uses `sslmode=require`) | **No** (admin only) |
| `MIGRATION_EXPECTED_HOST` | `migrate.py`, `verify_migration_connection.py` | Expected Neon hostname for migration host-pinning (non-secret) | **No** (admin only) |

## 12. Local Execution Commands

All commands below match the actual CLI interfaces in the repository scripts.

### Administrative Setup (Manual Only)

> `verify_migration_connection.py`, `migrate.py`, and `admin_seed_markets.py` intentionally do **not** call `load_dotenv()`. Export their required variables into your shell session rather than storing administrative/owner credentials in `.env`.

```bash
# Optional: verify neondb_owner connection in read-only mode (prompts masked URL; requires MIGRATION_EXPECTED_HOST)
python verify_migration_connection.py

# Apply schema migration 002 atomically (requires MIGRATION_DATABASE_URL + MIGRATION_EXPECTED_HOST)
python migrate.py --sql migrations/002_normalize_schema.sql

# Seed/verify all 210 Tamil Nadu markets (dry-run by default; add --commit to persist)
python admin_seed_markets.py --json data/market_coordinates.json --state "Tamil Nadu"
python admin_seed_markets.py --json data/market_coordinates.json --state "Tamil Nadu" --commit
```

> `migrations/003_add_public_exporter_role.sql` is **not** executed by `migrate.py`; review and execute it manually as the schema owner, then provision the `crop_public_exporter` password out-of-band.

### Routine ETL & Public Export

```bash
# 1. Extract a new batch (extract.py does NOT yet expose argparse CLI flags;
#    running `python extract.py` executes a 50-record validation sample via extract_and_save())
python -c "import extract; extract.extract_batch(batch_id='<new_batch_id>', state='Tamil Nadu', batch_size=100, max_records=None, raw_root='data/raw', manifests_root='data/manifests')"

# 2. Transform and apply approved Scenario A V2 market mapping + quarantine
python transform.py \
  --input-dir "data/raw/<new_batch_id>" \
  --output-csv "data/processed/<new_batch_id>.csv" \
  --manifest "data/manifests/<new_batch_id>.json" \
  --mapping "data/mappings/tamil_nadu_20261209_refresh_01_scenario_a_v2.json" \
  --quarantine-csv "data/quarantine/<new_batch_id>_unresolved.csv"

# 3. Load dry-run (default: force_rollback=True)
python load.py \
  --csv "data/processed/<new_batch_id>.csv" \
  --batch-id "<new_batch_id>" \
  --manifest "data/manifests/<new_batch_id>.json"

# 4. Load commit (persists verified rows to Neon PostgreSQL)
python load.py \
  --csv "data/processed/<new_batch_id>.csv" \
  --batch-id "<new_batch_id>" \
  --manifest "data/manifests/<new_batch_id>.json" \
  --commit

# 5. Read-only schema row-count inspection (runs as crop_pipeline_app)
python db_setup.py

# 6. Export sanitized public JSON snapshot (runs read-only as crop_public_exporter)
python export_public_json.py --output-dir build/data
```

### Standalone Enrichment (Optional / Local CSV Only)

```bash
# Reads data/processed_prices.csv (falls back to synthetic in-memory test if absent)
python enrich.py
```

## 13. Testing Instructions

Run the exact CI-safe unit test command configured in `.github/workflows/etl_and_export.yml` from the repository root:

```bash
pytest test_export_public_json.py test_extract_retries.py test_load_8g15.py test_transform_8g13.py test_transform_8g18.py -v
```

| Test File | Test Count | Coverage |
| :--- | :---: | :--- |
| `test_export_public_json.py` | `26` | Exporter URL/TLS/host checks, role verification, payload builders, forbidden-field rejection, manifest validation, atomic staging swap & rollback |
| `test_extract_retries.py` | `10` | Retry/backoff limits, `Retry-After` parsing, secret redaction, HTTP 200 pagination anomaly validation & retries |
| `test_load_8g15.py` | `5` | Mapped-mode validation, manifest SHA-256 verification, role check, `target_market_id` checks, rollback/commit metrics |
| `test_transform_8g13.py` | `5` | Batch mapping, quarantine accounting, empty quarantine header-only CSV & SHA-256, overwrite refusal |
| `test_transform_8g18.py` | `6` | Scenario A V2 mapping counts/exclusions and collision rejection (`4` tests auto-skip via `@pytest.mark.skipif` when local Git-ignored artifacts are absent) |

All five test files are mocked/`tmp_path` CI-safe and require no live database or API credentials.

## 14. GitHub Actions Workflow

Workflow file: [`.github/workflows/etl_and_export.yml`](.github/workflows/etl_and_export.yml)

**Trigger:** Manual `workflow_dispatch` **only**. Automatic scheduling (e.g., `schedule: cron`) is **not** currently implemented.

**Concurrency:** Group `crop-pipeline-etl` with `cancel-in-progress: false`. Top-level permissions: `contents: read`.

### Workflow Inputs

| Input | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `batch_id` | Yes | — | New unique batch ID (`[A-Za-z0-9_-]`). `tamil_nadu_20260910_baseline` and any batch ID containing `20261209` are blocked. |
| `state` | No | `"Tamil Nadu"` | State filter passed to `extract.extract_batch()`. |
| `load_mode` | Yes | `"dry-run"` | Choice: `dry-run` or `commit`. |
| `confirm_production_commit` | No | `""` | Must equal `COMMIT_PRODUCTION` exactly when `load_mode=commit`. |

### Jobs & Execution Flow

1. **`validate-and-test`:** Checks out repo, verifies no `.env` file exists, validates inputs and Scenario A V2 mapping file, rejects blocked completed batch IDs, and runs the 5 CI-safe pytest files.
2. **`extract-and-transform`:** Uses `AGMARKNET_API_KEY` secret only. Runs `extract.extract_batch(..., batch_size=100)`, transforms via `transform.py` with the approved Scenario A V2 mapping, validates manifest completeness, `processed_input + quarantine == fetched`, row counts, and SHA-256 checksums, and uploads `batch-validated-<batch_id>` (`14`-day retention).
3. **`load-dry-run`:** Uses `DATABASE_URL` secret only. Downloads `batch-validated-<batch_id>` and runs `load.py` **without `--commit`** (guaranteed transaction rollback).
4. **`load-production`:** Runs **only** when `load_mode == 'commit'` **and** `confirm_production_commit == 'COMMIT_PRODUCTION'`, and is gated by the GitHub **`production-load` environment** approval requirement. Re-checks manifest guards (blocks exclusively `2026-12-09` data) before running `load.py --commit`.
5. **`export-public-json`:** Uses `EXPORT_DATABASE_URL` and `EXPORT_EXPECTED_HOST` secrets only. Runs after dry-run (when `load-production` is `skipped`) or after a successful `load-production` commit. Runs `export_public_json.py --output-dir build/data`, confirms exact output file list and no leftover `.export_*` directories, runs `validate_staged_snapshot()`, scans all JSON files for sensitive substrings (connection URL schemes, database host fragments, secret keywords), and uploads `public-json-snapshot-<batch_id>` (`30`-day retention).

## 15. Security Design

- **GitHub Actions Secrets Isolation:** Each job receives only the secret(s) it requires (`AGMARKNET_API_KEY` for extraction, `DATABASE_URL` for loading, `EXPORT_DATABASE_URL` and `EXPORT_EXPECTED_HOST` for export). Every job aborts if a `.env` file is present in the runner checkout.
- **Separate ETL and Public Exporter Credentials:** Routine price writes use `crop_pipeline_app` (`DATABASE_URL`); public JSON exports use read-only, column-limited `crop_public_exporter` (`EXPORT_DATABASE_URL`); administrative seeding and migrations use separate credentials excluded from CI.
- **Least-Privilege Database Roles:** Defined in SQL (`002_normalize_schema.sql`, `003_add_public_exporter_role.sql`) and verified at runtime per role:
  - `load.py` (`crop_pipeline_app`) and `export_public_json.py` (`crop_public_exporter`) enforce exact `session_user`/`current_user`, `neondb`, no elevated privileges (`superuser`, `createrole`, `createdb`, `replication`, `bypassrls`, `neon_superuser`, `pg_read_all_data`, `pg_write_all_data`, or admin roles), and zero role memberships (`export_public_json.py` also requires `NOINHERIT` and `transaction_read_only = 'on'`).
  - `admin_seed_markets.py` (`crop_admin_operator`) enforces zero elevated cluster/global-data privileges while requiring `crop_market_admin` (`USAGE`) membership.
  - `migrate.py` (`neondb_owner`) audits exact attributes, memberships, and object ownership for `neondb_owner`, `crop_market_admin`, `crop_admin_operator`, and `crop_pipeline_app` before applying migration `002` (blocking `neondb_owner` from holding `crop_market_admin` `USAGE` or `SET`).
- **TLS Certificate Verification & Hostname Validation:**
  - `load.py`, `admin_seed_markets.py`, and `export_public_json.py` enforce `sslmode="verify-full"` with `sslrootcert=certifi.where()` and verify the connected server hostname (`conn.info.host`) against the expected host before executing queries.
  - `export_public_json.py` additionally rejects libpq URL query-parameter overrides (`host`, `hostaddr`, `dbname`, `user`, `sslrootcert`, `sslcert`, `sslkey`, `service`) and requires exactly one `sslmode=verify-full` parameter.
  - `migrate.py` and `verify_migration_connection.py` validate the URL hostname and connected host against `MIGRATION_EXPECTED_HOST`.
- **Production Approval Protection:** Production inserts require (1) `load_mode=commit`, (2) `confirm_production_commit=COMMIT_PRODUCTION`, (3) a passing dry-run, and (4) GitHub `production-load` environment approval.
- **No Credentials in Frontend or Git:** `.env`, `.env.*` (except `.env.example`), raw/processed/quarantine/manifest data, `/build/`, `scratch/`, and ad-hoc diagnostic scripts are excluded by [`.gitignore`](.gitignore). `extract.py` redacts raw and URL-encoded API keys from error logs, and `etl_and_export.yml` scans exported JSON for forbidden substrings before artifact upload.

## 16. Current Project Status

The backend pipeline, Neon PostgreSQL schema, least-privilege roles, public JSON exporter, and manual GitHub Actions workflow are **implemented and previously verified in production** (latest documented execution: **Run #6**).

### Production Database State (After Run #6 — Previously Verified)

| Metric | Documented Value |
| :--- | :--- |
| Database | Neon PostgreSQL (`neondb`) |
| Total market records (`public.markets`) | `210` (`206` `verified`, `4` `NEEDS_REVIEW` with `NULL` coordinates) |
| Total production price records (`public.prices`) after Run #6 | `12,210` |
| Previous December 9, 2026 batch | `5,927` records |
| December 22, 2026 batch (Run #6) | `6,283` inserted records |

### Latest Successful Workflow — Run #6 (Previously Verified)

| Stage / Metric | Verified Result |
| :--- | :--- |
| Workflow status | Completed successfully (`workflow_dispatch`) |
| Records fetched | `7,204` |
| Records processed | `6,283` |
| Records quarantined | `921` |
| Duplicates | `0` |
| Production records inserted | `6,283` |
| Public JSON export | Completed successfully |

### Latest Public JSON Snapshot (Run #6)

| Artifact | Verified Result |
| :--- | :--- |
| `manifest.json` | Generated (`total` production price records: `12,210`; `latest_arrival_date`: `2026-12-22`) |
| `markets.json` | `206` verified market records |
| `prices_latest.json` | `6,283` price records (`arrival_date`: `2026-12-22`) |

> **Audit transparency:** Production Run #6 counts and `2026-12-22` snapshot totals above are recorded from the verified production execution report provided for this audit. All repository code, SQL migrations, workflow YAML, `.env.example`, `.gitignore`, tracked mapping/coordinate files, and local December 9 artifacts were inspected directly.

## 17. Known Limitations and Future Improvements

### Known Limitations

- **Manual Workflow Trigger Only:** `.github/workflows/etl_and_export.yml` runs solely via `workflow_dispatch`; automated daily scheduling is **not** yet implemented.
- **No `argparse` CLI in `extract.py`:** `extract.py` imports `argparse` but its `__main__` entrypoint runs a 50-record sample via `extract_and_save()`; batch extraction currently requires calling `extract.extract_batch()` via Python.
- **Hardcoded Expected Host in Two Scripts:** `load.py` and `admin_seed_markets.py` currently define their expected Neon hostname as a module constant rather than reading an environment variable like `EXPORT_EXPECTED_HOST` or `MIGRATION_EXPECTED_HOST`.
- **TLS Mode Consistency in Helper Scripts:** `migrate.py` and `db_setup.py` do not explicitly enforce `sslmode="verify-full"` with `sslrootcert=certifi.where()` in Python (unlike `load.py`, `admin_seed_markets.py`, and `export_public_json.py`), and `.env.example` lists `sslmode=require` on the `MIGRATION_DATABASE_URL` placeholder.
- **Quarantined & Unverified Markets:** `4` registered Tamil Nadu markets remain `NEEDS_REVIEW` without coordinates, and `30` source market keys are excluded under the Scenario A V2 mapping until independently verified. (In Run #6, `921` of `7,204` fetched rows were quarantined.)
- **Latest-Date Price Snapshot Only:** `prices_latest.json` contains records only for `latest_arrival_date`; historical multi-day time series are stored in Neon PostgreSQL (`12,210` rows) but not yet exported as a separate public JSON feed.
- **Standalone Enrichment Script:** `enrich.py` runs only on local `data/processed_prices.csv` using an illustrative reference coordinate and transport rate; it is not integrated into the automated pipeline.
- **Migration Ledger Scope:** `migrations/003_add_public_exporter_role.sql` is applied manually and is not tracked inside `public.schema_migrations` by `migrate.py`.
- **Completed Batch Guard Scope:** The workflow input guard explicitly blocks `tamil_nadu_20260910_baseline`, batch IDs containing `20261209`, and manifests with exclusively `2026-12-09` arrival dates; it does not dynamically block `2026-12-22` (idempotency still relies on `ON CONFLICT DO NOTHING`).
- **Repository Hygiene:** Phase docs under `docs/` (for example, `PHASE_1_API_RESEARCH.md` listing `filters[state]` instead of `filters[state.keyword]`) reflect earlier project phases and may differ from current code.

### Planned / Future Improvements

- External React/Vite frontend consuming `manifest.json`, `markets.json`, and `prices_latest.json` with prominent `latest_arrival_date` / freshness display.
- Public static JSON hosting (e.g., GitHub Pages) decoupled from ephemeral workflow artifacts.
- Optional scheduled automation (e.g., cron trigger) after operational cadence and quarantine review policy are finalized.
- Add `argparse` CLI flags to `extract.py` and move expected hostnames in `load.py` / `admin_seed_markets.py` to non-secret environment variables.
- Review and resolve the `4` `NEEDS_REVIEW` markets and quarantined market keys where official geographic evidence becomes available.
- Optional historical trend / commodity-index JSON exports if required by the frontend.

---

## Repository Structure

```text
.
├── .github/workflows/
│   └── etl_and_export.yml          # Manual workflow_dispatch ETL & public JSON export
├── data/
│   ├── mappings/                   # Tracked Scenario A market mapping JSON files
│   ├── market_coordinates.json     # 210 TN markets (206 verified, 4 NEEDS_REVIEW)
│   └── market_coordinates_review.csv
├── docs/                           # Phase 1–6 engineering notes & Neon setup guide
├── migrations/
│   ├── 002_normalize_schema.sql    # Canonical normalized schema, triggers, least-privilege ACLs
│   ├── 002_rollback.sql            # Empty-table-only rollback to legacy schema
│   └── 003_add_public_exporter_role.sql  # Manual column-level read-only exporter role SQL
├── extract.py                      # Hardened AGMARKNET extractor & manifest writer
├── transform.py                    # Cleaning, mapping, quarantine, collision gate, SHA-256
├── load.py                         # Fail-closed transactional loader (crop_pipeline_app)
├── export_public_json.py           # Read-only public JSON exporter (crop_public_exporter)
├── admin_seed_markets.py           # Admin market registration (crop_admin_operator)
├── migrate.py                      # Atomic migration 002 runner (neondb_owner)
├── db_setup.py                     # Read-only schema inspector (delegates DDL to migrate.py)
├── verify_migration_connection.py  # Masked interactive read-only owner connection verifier
├── enrich.py                       # Standalone local CSV distance/net-price/trend script
├── test_export_public_json.py      # CI-safe exporter tests (26)
├── test_extract_retries.py         # CI-safe extraction retry/pagination tests (10)
├── test_load_8g15.py               # CI-safe loader tests (5)
├── test_transform_8g13.py          # CI-safe transform/quarantine tests (5)
├── test_transform_8g18.py          # Mapping & artifact tests (6; 4 gated via skipif)
├── requirements.txt                # Pinned runtime dependencies
├── requirements-dev.txt            # Runtime + pytest
├── .env.example                    # Placeholder environment variable template
├── .gitignore                      # Excludes .env, data outputs, build/, scratch/, local tools
└── README.md
```

*Git-ignored local paths include `.env`, `data/raw/`, `data/processed/`, `data/quarantine/`, `data/manifests/`, `build/`, `scratch/`, and local diagnostic scripts.*
