# Phase 3 — Data Cleaning & Transformation

## Objective
The objective of Phase 3 is to transform the raw JSON market data extracted in Phase 2 into a clean, standardized pandas DataFrame, ensuring the data is ready for downstream analytical processes and database loading without altering the fundamental market values.

## Input
The pipeline expects original, unaltered API JSON payloads in the `data/raw/` directory. Phase 2 has successfully retrieved genuine raw API data, which is now used for the end-to-end transformation.

## Transformation Steps

1. **Load raw JSON**: Loads all available JSON files dynamically from `data/raw/` using `glob`. Extracts the `"records"` arrays and combines them into a single pandas DataFrame.
2. **Standardize columns**: Converts all column headers to lowercase and replaces spaces with underscores (e.g., `Arrival Date` → `arrival_date`). Verifies the presence of required fields (state, district, market, commodity, arrival_date, min_price, max_price, modal_price).
3. **Remove duplicates**: Identifies and drops exact row duplicates to prevent redundant inserts, keeping the first occurrence.
4. **Convert prices**: Uses `pd.to_numeric(..., errors="coerce")` to safely cast `min_price`, `max_price`, and `modal_price` to float. Invalid string prices safely become `NaN`.
5. **Remove invalid modal prices**: Discards rows where `modal_price` is missing (`NaN`) or `<= 0`, as the modal price is the project's primary benchmark.
6. **Normalize commodity**: Trims surrounding whitespace and converts commodity names to Title Case for consistent grouping (e.g., `" tomato "` → `"Tomato"`).
7. **Normalize market**: Trims whitespace and applies Title Case to market names.
8. **Normalize state and district**: Safely applies `.strip().title()` to geographic fields, ensuring geographic strings are uniform.
9. **Parse dates**: Converts `arrival_date` from `DD/MM/YYYY` to `YYYY-MM-DD` standard datetime format. Invalid dates (e.g., `32/13/2026`) are coerced to `NaT`, and corresponding unusable rows are safely removed.
10. **Validate**: Generates a detailed console report showing input/output row counts, removals, and missing values.

## Real Data Validation
- **Source file**: `data/raw/all_markets_2026-08-21_batch_1.json` (and other raw JSON files)
- **Input row count**: 3
- **Output row count**: 2
- **Exact duplicates removed**: 1
- **Rows removed (missing modal_price)**: 0
- **Rows removed (modal_price <= 0)**: 0
- **Rows removed (invalid dates)**: 0
- **Date validation**: PASS (parsed correctly, no missing values)
- **Price validation**: PASS (modal price is positive, min_price <= max_price)
- **Output file**: `data/processed_prices.csv`

## Synthetic Validation Note
*Note: Before real data was available, the data cleaning logic was successfully validated against structural synthetic data designed to match the verified API schema. The output was safely written to `data/synthetic_test_processed.csv`.*

## Output
When running with genuine raw data, the cleaned DataFrame is persisted to:
`data/processed_prices.csv` (Saved without index to prevent index column leakage).

## Phase 3 Status

- Raw loading: PASS
- Schema validation: PASS
- Column normalization: PASS
- Duplicate removal: PASS
- Price conversion: PASS
- Modal price validation: PASS
- Commodity normalization: PASS
- Market normalization: PASS
- Date parsing: PASS
- Processed output: PASS
- Documentation: PASS
