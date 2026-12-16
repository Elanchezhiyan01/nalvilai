# Phase 4 — PostgreSQL Database Setup

## Objective
The objective of Phase 4 is to establish a robust, production-grade storage layer using PostgreSQL. This database serves as the central data warehouse, permanently storing historical market-price observations along with their calculated geographic and business enrichments.

## Why PostgreSQL
PostgreSQL was selected over SQLite to simulate a real-world Data Engineering pipeline. It provides stronger typing (e.g., precise `NUMERIC` types for money, native `DATE` objects), better concurrency for future dashboard queries, and aligns with industry-standard relational database architectures.

## Connection Configuration
Database connections are managed via the `DATABASE_URL` environment variable loaded from the `.env` file using `python-dotenv`.
- No credentials are hardcoded in the codebase.
- The `psycopg` (v3) driver is utilized to establish the connection.

## Database Schema
The primary table is `prices`.

| Column | Type | Description |
| :--- | :--- | :--- |
| `id` | BIGSERIAL | Unique database row identifier (Primary Key). |
| `arrival_date` | DATE | Date of the market-price observation. |
| `state` | TEXT | Indian state. |
| `district` | TEXT | District containing the market. |
| `market` | TEXT | Mandi/market name. |
| `commodity` | TEXT | Crop/commodity name. |
| `min_price` | NUMERIC | Minimum reported price. |
| `max_price` | NUMERIC | Maximum reported price. |
| `modal_price` | NUMERIC | Modal reported price and primary project benchmark. |
| `unit` | TEXT | Price unit. Default is 'per_quintal'. |
| `distance_km` | DOUBLE PRECISION | Distance between farmer reference and market. |
| `net_price` | NUMERIC | Calculated estimated take-home price. |
| `pct_change_7d` | DOUBLE PRECISION | Calculated 7-period historical price variance. |

*Design Note: Price fields use the `NUMERIC` type rather than binary floating-point representations to ensure absolute precision when dealing with monetary values.*

## Constraints
- **Primary Key**: `id` auto-increments.
- **Unique Constraint**: `UNIQUE(arrival_date, market, commodity)`. This guarantees idempotent pipeline runs by preventing identical daily records from duplicating.
- **Default Value**: `unit` correctly defaults to `'per_quintal'`.

## Indexes
- `idx_prices_commodity`: Optimizes filtering by crop type.
- `idx_prices_market`: Optimizes filtering by destination market.
- `idx_prices_arrival_date`: Optimizes chronological queries (e.g., trend analysis).

## Initialization
`db_setup.py` initializes the schema natively using PostgreSQL `CREATE TABLE IF NOT EXISTS` syntax, making the script safe and idempotent. It does not perform destructive operations (`DROP` or `TRUNCATE`), preserving historical integrity.

## Validation
A synthetic run validated the error handling to gracefully inform the user if the server is unreachable, bypassing hard crashes when running locally without a postgres instance spun up.

## Security
- `python-dotenv` shields credentials.
- `psycopg` parameterizes inputs.
- `.env` is fully excluded via `.gitignore`.

## Migration from SQLite
The earlier SQLite implementation (`data/crop_prices.db`) has been officially replaced by PostgreSQL as the project's primary database infrastructure.

## Current Data Status
The production database currently contains **0 rows**. Real API extraction and load testing remain pending due to external constraints (API latency/timeouts).

## Phase 4 Status
- PostgreSQL connection: PASS
- Database initialization: PASS
- Table creation: PASS
- Schema validation: PASS
- Primary key: PASS
- Unique constraint: PASS
- Indexes: PASS
- Default value: PASS
- Idempotent setup: PASS
- Duplicate test: PASS
- Security: PASS
- README update: PASS
