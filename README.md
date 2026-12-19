# Tamil Nadu Crop Price Transparency Pipeline

## Project Overview

An end-to-end Python Data Engineering pipeline that collects, normalizes, validates, and stores daily agricultural market prices from India's official government data source (data.gov.in / AGMARKNET) into a normalized Neon PostgreSQL database, preparing public-safe price and market data for downstream farmer transparency tools.

## Version 1 Scope

Tamil Nadu is the initial target region for Version 1 (210 registered markets: 206 `verified` with coordinates and 4 `NEEDS_REVIEW` with null coordinates). The normalized schema uses a multi-state composite natural key `(state, district, market_name)` to support future expansion to other Indian states.

## Architecture

```text
data.gov.in / AGMARKNET API
        ↓
extract.py (Raw paginated JSON + batch manifest)
        ↓
transform.py (Cleaning, market mapping, quarantine, SHA-256 stamping)
        ↓
load.py (Fail-closed validation + idempotent insert as crop_pipeline_app)
        ↓
Neon PostgreSQL (Normalized public.markets + public.prices)
        ↓
export_public_json.py (Read-only public JSON export as crop_public_exporter)
        ↓
[Implemented Locally, Not Yet Executed on GitHub] .github/workflows/etl_and_export.yml
        ↓
[Planned] External React/Vite Frontend (GitHub Pages)
```

## Technology Stack

- **Language:** Python 3 (3.13)
- **Data Processing:** Pandas, NumPy
- **Extraction & TLS:** Requests, python-dotenv, certifi
- **Database:** Neon PostgreSQL (>= 15.0; normalized schema in `migrations/002_normalize_schema.sql`), psycopg (v3)
- **Testing:** pytest (mocked DB and `tmp_path` unit tests)
- **Planned Frontend:** External React / Vite application hosted on GitHub Pages

## Project Status

### Completed Production Capabilities
- **Git & GitHub Repository Setup:** Git initialized and initial baseline commits pushed to `origin/main` (`https://github.com/Elanchezhiyan01/tamil-nadu-crop-price.git`).
- **Normalized Database Schema (`migrations/002_normalize_schema.sql`):** `public.markets`, `public.prices` (`NUMERIC(12,2)` monetary constraints, `UNIQUE NULLS NOT DISTINCT`), `public.schema_migrations`, role-based market protection triggers, and least-privilege ACLs (`crop_pipeline_app`, `crop_market_admin` / `crop_admin_operator`).
- **Migration & Verification (`migrate.py`, `db_setup.py`, `verify_migration_connection.py`):** Atomic transactional migration with advisory locks and host-pinning.
- **Administrative Market Seeding (`admin_seed_markets.py`):** Idempotent registration and verification protection for the 210 Tamil Nadu markets in `data/market_coordinates.json`, defaulting to dry-run (`force_rollback=True`) unless `--commit` is passed.
- **Batch ETL Pipeline (`extract.py`, `transform.py`, `load.py`):** Batch-isolated extraction with manifests (`extract.extract_batch()`), deterministic market mapping/quarantine (`data/mappings/tamil_nadu_20261209_refresh_01_scenario_a_v2.json`) including header-only empty quarantine CSV handling and SHA-256 checksums when zero records are quarantined, SHA-256 integrity checks, and fail-closed transactional loading as `crop_pipeline_app` (dry-run by default; `--commit` to persist).
- **Phase 5 CSV Enrichment (`enrich.py`):** Standalone Haversine distance, transport-adjusted net price, and 7-day trend calculations on CSV inputs.
- **Public-Safe JSON Exporter (`export_public_json.py` & `migrations/003_add_public_exporter_role.sql`):** Least-privilege `crop_public_exporter` role provisioned and verified against production Neon (column-level `SELECT` only; no writes, no `schema_migrations`, no sequences). First production export validated locally in `build/data/` (`manifest.json`, `markets.json`, `prices_latest.json`: 206 verified markets, 5,927 prices, historical `arrival_date = 2026-12-09`, checksums and forbidden-field checks passed).
- **Packaging & CI-Safe Tests (`requirements.txt`, `requirements-dev.txt`, `test_*.py`):** Dependencies pinned (`requests`, `python-dotenv`, `psycopg[binary]`, `pandas`, `numpy`, `certifi`, `pytest`); local-artifact tests in `test_transform_8g18.py` are gated with `@pytest.mark.skipif(...)`, and `test_init_public_exporter_temp_password.py` (which imports from Git-ignored `scratch/`) is excluded from CI.
- **GitHub Actions Workflow (`.github/workflows/etl_and_export.yml`):** Implemented locally (`workflow_dispatch`-only, dual-path dry-run and approval-gated production commit, per-step secret isolation, read-only exporter artifact upload) — **not yet published or executed on GitHub**.

### Pending Operational Work
- **Publish Backend Changes:** Review, stage, commit, and push the untracked Phase 8H/8N/8Q files (`export_public_json.py`, `migrations/003_add_public_exporter_role.sql`, `test_export_public_json.py`, `.github/workflows/etl_and_export.yml`) along with updated `.gitignore`, `.env.example`, and `README.md`.
- **GitHub Actions Setup & First Dry-Run:** Configure the `production-load` environment with required reviewers, add Actions secrets (`AGMARKNET_API_KEY`, `DATABASE_URL`, `EXPORT_DATABASE_URL`, `EXPORT_EXPECTED_HOST`), and run an initial manual `dry-run` workflow on a new post-`2026-12-09` batch ID.
- **CLI Hardening:** Add `argparse` CLI support to `extract.py` (currently invoked via `extract.extract_batch()`).

### Future / Planned Work
- **React / Vite Frontend Integration (External Repo):** Build the frontend consuming the exported `manifest.json`, `markets.json`, and `prices_latest.json` feeds, displaying `latest_arrival_date` prominently so historical data is never presented as live prices.
- **GitHub Pages Hosting & Scheduled Automation:** Configure public static JSON hosting (GitHub Pages) and optional scheduled `workflow_dispatch` replacement after dry-run and production automation are proven.

## Execution Order

1. **Schema Migration (Admin/Owner):**
   ```bash
   python migrate.py
   ```
2. **Market Registration (Admin, dry-run then `--commit`):**
   ```bash
   python admin_seed_markets.py [--commit]
   ```
3. **Extraction:** Run batch extraction via `extract.py` (`extract_batch()`).
4. **Transformation & Mapping:**
   ```bash
   python transform.py --input-dir data/raw/<batch_id> --output-csv data/processed/<batch_id>.csv --manifest data/manifests/<batch_id>.json --mapping <mapping.json> --quarantine-csv data/quarantine/<batch_id>_unresolved.csv
   ```
5. **Loading (Routine App Role, dry-run then `--commit`):**
   ```bash
   python load.py --csv data/processed/<batch_id>.csv --batch-id <batch_id> --manifest data/manifests/<batch_id>.json [--commit]
   ```
6. **Read-Only Schema Inspection:**
   ```bash
   python db_setup.py
   ```

7. **Public JSON Export (Read-Only Exporter Role):**
   ```bash
   python export_public_json.py --output-dir build/data
   ```

## Folder Structure

- `.github/workflows/`: Manual `workflow_dispatch` ETL and read-only public JSON export workflow (`etl_and_export.yml`; not yet published or executed).
- `migrations/`: Canonical SQL migrations (`002_normalize_schema.sql`, `003_add_public_exporter_role.sql`) and rollback (`002_rollback.sql`).
- `data/`: Tracked reference data (`market_coordinates.json`, `market_coordinates_review.csv`) and market mappings (`data/mappings/`). Raw, quarantine, processed CSVs, and batch manifests remain local/Git-ignored.
- `build/`: Local generated JSON export snapshots (`build/data/`; Git-ignored).
- `docs/`: Phase-by-phase architectural documentation and Neon setup guide.
- `*.py`: Modular pipeline, migration, exporter, verification, and test scripts.

## Setup Overview

1. Ensure Python 3.13+ is installed.
2. Install dependencies: `pip install -r requirements-dev.txt` (includes `requirements.txt` plus `pytest`).
3. Copy `.env.example` to `.env` and configure `AGMARKNET_API_KEY`, `DATABASE_URL`, `EXPORT_DATABASE_URL`, and `EXPORT_EXPECTED_HOST` (keep `MARKET_ADMIN_DATABASE_URL` and `MIGRATION_DATABASE_URL` out of routine CI environments).
4. Run CI-safe tests: `pytest test_export_public_json.py test_load_8g15.py test_transform_8g13.py test_transform_8g18.py -v`.

## Security Note

All API keys and database connection strings are managed via environment variables (`.env` and `/build/` are excluded by `.gitignore`). Routine loading (`load.py`), administrative seeding (`admin_seed_markets.py`), and public JSON export (`export_public_json.py`) enforce `sslmode=verify-full` with `certifi`, host verification, and least-privilege PostgreSQL roles (`crop_pipeline_app`, `crop_admin_operator`, `crop_public_exporter`). No credentials or secrets are hardcoded in the repository.
