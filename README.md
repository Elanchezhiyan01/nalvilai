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
[Pending] Read-only Public JSON Export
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
- **Normalized Database Schema (`migrations/002_normalize_schema.sql`):** `public.markets`, `public.prices` (`NUMERIC(12,2)` monetary constraints, `UNIQUE NULLS NOT DISTINCT`), `public.schema_migrations`, role-based market protection triggers, and least-privilege ACLs (`crop_pipeline_app`, `crop_market_admin` / `crop_admin_operator`).
- **Migration & Verification (`migrate.py`, `db_setup.py`, `verify_migration_connection.py`):** Atomic transactional migration with advisory locks and host-pinning.
- **Administrative Market Seeding (`admin_seed_markets.py`):** Idempotent registration and verification protection for the 210 Tamil Nadu markets in `data/market_coordinates.json`, defaulting to dry-run (`force_rollback=True`) unless `--commit` is passed.
- **Batch ETL Pipeline (`extract.py`, `transform.py`, `load.py`):** Batch-isolated extraction with manifests, deterministic market mapping/quarantine, SHA-256 integrity checks, and fail-closed transactional loading as `crop_pipeline_app` (dry-run by default; `--commit` to persist).
- **Phase 5 CSV Enrichment (`enrich.py`):** Standalone Haversine distance, transport-adjusted net price, and 7-day trend calculations on CSV inputs.

### Pending Deployment Work
- **CLI & Packaging Hardening:** Add `argparse` CLI support to `extract.py` and complete `requirements.txt` (`pandas`, `numpy`, `certifi`, `pytest`).
- **Public-Safe JSON Export:** Provision a dedicated `SELECT`-only PostgreSQL exporter role and implement the JSON export script.
- **GitHub Publication & CI/CD:** Initialize Git, gate local-data tests (`test_transform_8g18.py`) for CI, and configure GitHub Actions workflows for automated testing, manual ETL runs, and JSON export.

### Planned Frontend Work
- **React / Vite Frontend (GitHub Pages):** External web application consuming the exported public-safe market and price JSON feeds.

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

## Folder Structure

- `migrations/`: Canonical SQL migration (`002_normalize_schema.sql`) and rollback (`002_rollback.sql`).
- `data/`: Tracked reference data (`market_coordinates.json`, `market_coordinates_review.csv`), market mappings (`data/mappings/`), and batch manifests (`data/manifests/`). Raw, quarantine, and large processed CSVs remain local.
- `docs/`: Phase-by-phase architectural documentation and Neon setup guide.
- `*.py`: Modular pipeline, migration, verification, and test scripts.

## Setup Overview

1. Ensure Python 3.13+ is installed.
2. Install dependencies: `pip install -r requirements.txt` (ensure `pandas`, `numpy`, `certifi`, and `pytest` are installed).
3. Copy `.env.example` to `.env` and configure `AGMARKNET_API_KEY` and `DATABASE_URL` (keep `MARKET_ADMIN_DATABASE_URL` and `MIGRATION_DATABASE_URL` out of routine CI environments).
4. Run unit tests: `pytest test_load_8g15.py test_transform_8g13.py`.

## Security Note

All API keys and database connection strings are managed via environment variables (`.env` is excluded by `.gitignore`). Routine loading (`load.py`) and administrative seeding (`admin_seed_markets.py`) enforce `sslmode=verify-full` with `certifi`, host verification, and least-privilege PostgreSQL roles. No credentials or secrets are hardcoded in the repository.
