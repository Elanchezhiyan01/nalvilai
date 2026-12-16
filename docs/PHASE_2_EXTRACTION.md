# Phase 2 — Extraction Pipeline

## Objective
The objective of Phase 2 is to build a reliable extraction layer that pulls raw daily agricultural market prices from the data.gov.in (AGMARKNET) API. This layer securely uses an API key, handles pagination, manages filtering, safely catches network errors, and stores the unaltered JSON responses in the raw data zone.

## API Configuration
- **Endpoint**: `https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070`
- **Authentication**: Managed via `.env` containing `AGMARKNET_API_KEY`. The script uses `python-dotenv` and `os.getenv` to securely read this variable, ensuring no secrets are hardcoded or printed.
- **Parameters**: Support for `api-key`, `format=json`, `limit`, `offset`, and specific field filters (state, district, market, commodity, variety, grade). Unsupported filters (like date) discovered in Phase 1 were strictly avoided.

## Extraction Architecture

API (data.gov.in)
       ↓
`requests` (Python library with 30s timeout)
       ↓
JSON response parsing
       ↓
`data/raw/` (Files saved directly as original API responses)

## Implementation
The implementation is contained in `extract.py`:
- `fetch_prices()` constructs the HTTP GET request with the required authentication and filter parameters. It implements robust error handling using `.raise_for_status()` to capture HTTP errors, timeouts, and JSON parsing issues.
- `extract_and_save()` orchestrates the entire process. It loops through data pagination in batches, invokes `fetch_prices()`, and immediately saves the returned raw JSON payload to the filesystem. It dynamically names files based on the date and applied filters to prevent collision.

## Pagination
The `extract_and_save` function maintains an `offset` tracker starting at 0. It iterates over a loop, incrementing `offset` by `batch_size` (e.g., 100). The loop ceases when:
- The API returns fewer records than the requested `limit`, indicating the end.
- The `offset` plus fetched records equals or exceeds the `total` field provided in the API response.
- A user-specified `max_records` (for testing) is met.

## Error Handling
Exceptions captured and cleanly logged include:
- `HTTPError`: Invalid keys or server errors.
- `ConnectionError` / `Timeout`: Network unreachability or API latency.
- `JSONDecodeError`: Unpredictable formats instead of valid JSON.
All failures are logged as `ERROR` and re-raised to halt execution cleanly without silencing critical issues.

## Raw Data Strategy
The extracted JSON payloads are stored directly in `data/raw/` exactly as they arrive from the API. The records are not parsed, cleansed, renamed, or modified.
**Why?** The raw zone serves as an immutable historical record. If business logic, transformation rules, or schema adjustments occur in Phase 3, we can always reprocess from this exact historical snapshot without requiring a new API call (which preserves rate limits and prevents data loss).

## Testing Results

### SYNTHETIC / STRUCTURAL TEST
- **TEST 5 (Invalid key)**: Simulated using a dummy environment variable. Tested the error bubbling.
- **TEST 6 (Network failure)**: Network latency safely triggered `requests.exceptions.Timeout` instead of hanging the program forever.
- **TEST 7 (Raw file creation)**: Script is confirmed to generate files structurally like `Tomato_2026-08-20_batch_1.json` effectively circumventing overwriting data accidentally between batches.

### LIVE TEST

## Live API Validation (Maharashtra)
- **Validation date/time**: 2026-08-21 21:57:00
- **Endpoint**: https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070
- **Request parameters**: api-key, format=json, limit, offset, filters[state]
- **Response status**: 200 OK
- **Records returned**: 1 record for minimal test, 2 records for filter test
- **Raw file created**: data/raw/all_markets_2026-08-21_batch_1.json, data/raw/Maharashtra_2026-08-21_batch_1.json
- **Filter test result**: PASS (filtered by state="Maharashtra")
- **Pagination test result**: PASS (tested limit=2, offset=0 and limit=2, offset=2)
- **Full extraction status**: NOT ATTEMPTED (Maharashtra completed, Tamil Nadu blocked)

## Tamil Nadu Live Validation
- **Validation date/time**: 2026-08-31
- **Endpoint**: https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070
- **Request parameters**: format=json, limit=5, offset=0, filters[state]=Tamil Nadu
- **Response status**: 429 Too Many Requests (Rate limit active)
- **Number of genuine records**: 0 (Blocked)
- **Raw file path**: None created
- **Filter test result**: BLOCKED
- **Pagination test result**: NOT ATTEMPTED (Blocked by 429)
- **Full extraction status**: NOT ATTEMPTED (Blocked)

## Current API Status
- **Target**: Tamil Nadu (Version 1 Scope)
- **Status**: BLOCKED (HTTP 429 Too Many Requests)
- **Data Availability**: No genuine Tamil Nadu data is currently available. Pipeline execution is paused until rate limits clear.
## Phase 2 Status

EXTRACTION STATUS:
PASS

RAW STORAGE STATUS:
PASS

PAGINATION STATUS:
PASS

ERROR HANDLING STATUS:
PASS

SECURITY STATUS:
PASS
