# Phase 6 — Data Loading

## Purpose
The final phase of the pipeline is responsible for taking the processed and geographically/economically enriched data (`data/enriched_prices.csv`) and loading it permanently into the central PostgreSQL data warehouse (Neon). It ensures data integrity through strict validation and safe, idempotent insertion strategies.

## Input Schema
The expected input is a CSV file containing the following columns:
- `arrival_date`: Date of the market observation.
- `state`: The state where the market is located.
- `district`: The district of the market.
- `market`: The name of the APMC market.
- `commodity`: The name of the agricultural commodity.
- `min_price`: Minimum reported price.
- `max_price`: Maximum reported price.
- `modal_price`: The modal (most frequent) reported price.
- `distance_km`: Calculated geographic distance to the reference hub.
- `net_price`: Calculated net price factoring in transportation costs.
- `pct_change_7d`: Calculated 7-day rolling percentage change of the modal price.

*(Note: the pipeline may output `variety` and `grade`, but they are ignored during loading as the target schema does not require them)*

## PostgreSQL Target
**Table:** `public.prices`
The table relies on a composite unique constraint: `UNIQUE(arrival_date, market, commodity)`.

## Connection Configuration
Database connections are managed securely using `psycopg` via the `DATABASE_URL` environment variable sourced from `.env`. No connection strings or credentials are hardcoded into the pipeline scripts.

## Validation
Before executing any SQL, the `validate_input` function performs strict checks:
- Verifies all required columns exist.
- Validates that `arrival_date` can be parsed as a legitimate date.
- Ensures `market` and `commodity` are present and not empty.
- Casts numeric price and enrichment fields safely to avoid injection of garbage data.
Validation failures raise explicit errors rather than silently dropping rows.

## Conflict Strategy
The insertion logic uses an **upsert** strategy:
`ON CONFLICT (arrival_date, market, commodity) DO UPDATE`

This strategy was chosen so that if data for a specific market/commodity on a specific date is re-run (e.g., if a geographic coordinate is corrected and `net_price` is recalculated), the database will be updated with the newest, most accurate enrichment values rather than ignoring them or throwing a primary key violation.

## Transaction Handling
The entire load batch operates within a strict PostgreSQL transaction using the `with conn.transaction():` context manager.
If any insertion fails, the entire transaction is rolled back. This guarantees atomic loads where batches are never partially inserted.

## Testing Strategy
To safely validate the loader logic without corrupting the production database with temporary or validation data (like the Maharashtra test set), `load.py` implements a `test_mode`.
When `test_mode=True`, the script:
1. Begins a transaction.
2. Executes the inserts.
3. Re-executes the identical inserts to verify the `DO UPDATE` duplicate handling succeeds.
4. Explicitly raises a `psycopg.Rollback()` to discard the transaction.
5. Verifies the row count remains unchanged (0 rows added).

## Current Status
**PREPARED / NOT PRODUCTION-LOADED**
The loader script (`load.py`) is fully implemented and tested using safe rollback mechanisms. However, actual production loading is currently BLOCKED waiting for genuine Tamil Nadu enriched data. Phase 2 (Extraction) is experiencing an HTTP 429 Rate Limit from data.gov.in, preventing the acquisition of real target data.
