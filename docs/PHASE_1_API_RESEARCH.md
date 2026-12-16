# Phase 1 — API & Data Source Research

## 1. Project Objective

The goal of this project is to collect daily agricultural market prices from India's official government data source. We will clean, enrich, and store this data to eventually power a dashboard that answers: "Which nearby market gives the best effective price for a selected crop?"

## 2. Official Data Source

- **Dataset Name**: Current Daily Price of Various Commodities from Various Markets (Mandi)
- **Organization/Provider**: Ministry of Agriculture and Farmers Welfare (Source: AGMARKNET) via data.gov.in
- **Official URL**: https://data.gov.in
- **Dataset Description**: This dataset provides daily wholesale market prices (Minimum, Maximum, and Modal) for various agricultural commodities across different states, districts, and markets in India.
- **Why this dataset is suitable**: It is the official, centralized, and most authoritative government source for daily agricultural commodity prices in India, fulfilling the project requirements.

## 3. API Availability

- **API available**: Yes
- **Authentication required**: Yes
- **API key required**: Yes
- **Endpoint/resource ID**: `9ef84268-d588-465a-a308-a864a43d0070`
- **Documentation URL**: https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi (under Data API tab)

## 4. API Request Structure

GET `https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070`

Parameters:
- `api-key`: YOUR_API_KEY
- `format`: json (default), xml, or csv
- `offset`: Used for pagination (default 0)
- `limit`: Number of records to return
- `filters[state]`: Filter by state name
- `filters[district]`: Filter by district name
- `filters[market]`: Filter by market name
- `filters[commodity]`: Filter by commodity name
- `filters[variety]`: Filter by variety name
- `filters[grade]`: Filter by grade name

## 5. Actual Response Schema

| Field | Actual API Field Name | Data Type | Meaning | Required? |
|------|------------------------|-----------|---------|-----------|
| State | `state` | keyword | State Name | Yes |
| District | `district` | keyword | District Name | Yes |
| Market | `market` | keyword | Market Name | Yes |
| Commodity | `commodity` | keyword | Commodity Name | Yes |
| Variety | `variety` | keyword | Commodity Variety | No |
| Grade | `grade` | keyword | Quality Grade | No |
| Arrival Date | `arrival_date` | date | Date of market report (DD/MM/YYYY) | Yes |
| Minimum Price | `min_price` | double | Minimum price in Rs | Yes |
| Maximum Price | `max_price` | double | Maximum price in Rs | Yes |
| Modal Price | `modal_price` | double | Modal (most frequent) price in Rs | Yes |

## 6. Required Fields for Our Project

All required fields for the project are confirmed to be present in the actual API schema:
- arrival/reporting date -> `arrival_date`
- state -> `state`
- district -> `district`
- market -> `market`
- commodity/crop -> `commodity`
- minimum price -> `min_price`
- maximum price -> `max_price`
- modal price -> `modal_price`

## 7. Filtering Capabilities

- **State**: SUPPORTED (`filters[state]`)
- **District**: SUPPORTED (`filters[district]`)
- **Market**: SUPPORTED (`filters[market]`)
- **Commodity**: SUPPORTED (`filters[commodity]`)
- **Date**: NOT SUPPORTED (the `arrival_date` field is not listed in `field_exposed` for the API, and testing `filters[arrival_date]` had no effect, returning standard daily data).

## 8. Pagination / Limits

- **limit parameter**: `limit`
- **offset/page parameter**: `offset`
- **maximum response size**: The standard limit per request typically defaults to 10 but can be increased. The `total` available records for a given day is around ~17,500.
- **any rate limits if documented**: Rate limits apply based on the user's data.gov.in account limits.

## 9. Sample API Response

```json
{
    "created_date": "2021-08-02T21:19:28Z",
    "updated_date": "2026-08-20T13:00:46Z",
    "index_name": "9ef84268-d588-465a-a308-a864a43d0070",
    "title": "Current Daily Price of Various Commodities from Various Markets (Mandi)",
    "status": "ok",
    "total": 17445,
    "count": 1,
    "limit": "1",
    "offset": "0",
    "records": [
        {
            "state": "Odisha",
            "district": "Mayurbhanja",
            "market": "Baripada APMC",
            "commodity": "Banana - Green",
            "variety": "Banana - Green",
            "grade": "Medium",
            "arrival_date": "20/08/2026",
            "min_price": 2500,
            "max_price": 3000,
            "modal_price": 2800
        }
    ]
}
```

## 10. Data Quality Observations

- **Date format**: The `arrival_date` is formatted as `DD/MM/YYYY` (e.g., `20/08/2026`). This must be parsed and converted before loading into a database (usually requires `YYYY-MM-DD`).
- **Data type conversion**: Prices (`min_price`, `max_price`, `modal_price`) are returned as numbers (`double`), which is good, but missing values could potentially appear as nulls depending on OGD system quirks.

## 11. Risks / Problems

- **Date Filtering limitation**: Since server-side date filtering is not supported, we must pull the available active dataset (often daily data) and filter locally if we only want records for specific past dates.
- **Authentication**: An API key is required. This must be managed securely (e.g., via `.env`) and not hardcoded.
- **Pagination**: The total daily records are roughly 17,500. We will need to implement a loop utilizing `limit` and `offset` to fetch all data without hitting single-request size caps.

## 12. Phase 1 Decision

DATA SOURCE STATUS:
READY

API STATUS:
NEEDS API KEY

SCHEMA STATUS:
CONFIRMED

**Next Steps**: Phase 2 — Extraction can safely begin once an API key is securely provided via environment variables. The schema and capabilities are fully understood.
