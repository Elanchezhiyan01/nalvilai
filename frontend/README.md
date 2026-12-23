# Tamil Nadu Crop Price Dashboard

A mobile-first, bilingual (**Tamil** default / **English**) frontend web application helping Tamil Nadu farmers and analysts answer:

> **Which nearby market gives the best effective price for a selected crop?**

## Features & Routes

All 10 routes use React Router `HashRouter` for static GitHub Pages compatibility:

### Farmer Mode (Default)
- `/` — **Farmer Dashboard**: Bilingual crop search, highest/lowest modal prices, price spread, and top-paying markets ranked by `modal_price`.
- `/prices` — **Market Prices**: Filterable, sortable, paginated wholesale price table (`₹ per quintal`, 1 quintal = 100 kg).
- `/compare` — **Market Comparison**: Side-by-side comparison of 2–5 market entries with spread calculation and opt-in straight-line Haversine distance (`Use my location`).
- `/calculator` — **Net Return Calculator**: Gross revenue and net return calculation (`kg` or `quintal`), per-market transport cost inputs, loss flagging, and mandatory estimate disclaimer.
- `/map` — **Market Map**: OpenStreetMap + React Leaflet `CircleMarker` map displaying only `verified` markets with non-null coordinates.

### Analyst Mode
- `/analyst` — **Analytics Overview**: Data-derived KPI cards, top crops by reporting markets, and district modal price spreads.
- `/analyst/commodity` — **Commodity Price Analysis**: Min/modal/max price distribution across markets, varieties, and grades without merging distinct entries.
- `/analyst/district` — **District Comparison**: Per-district min, median, average, and max modal prices plus reporting market counts.
- `/analyst/trends` — **Historical Trends**: Displays **Insufficient Historical Data** when `< 2` distinct dates exist, or renders a multi-date modal price line chart when `>= 2` dates exist.
- `/analyst/quality` — **Data Quality & Coverage**: Master vs verified vs `NEEDS_REVIEW` vs reporting/non-reporting markets, missing coordinates, and export metadata.

## Sample Fixture Notice & Backend Handover Dependencies

This repository currently ships with **sample development fixtures** (`source_batch_id: "sample_dev_fixture_20261209"`) in `public/data/` for development and testing. The UI displays a non-blocking sample-dataset notice whenever fixture data is loaded.

Before production go-live, the backend owner needs to supply:
1. Genuine exported JSON files (`markets.json`, `commodities.json`, `prices.json`, `metadata.json`).
2. Confirmation of final field names and row counts.
3. Any rolling-window or monthly price-file splitting strategy for multi-date history.
4. Verified Tamil names for all crops, districts, and markets in `src/i18n/names.ta.json`.

## Local Development

```bash
npm install
npm run dev
```

## Testing & Production Build

```bash
npm test
npm run build
npm run preview
```

## GitHub Pages Deployment

- `vite.config.js` reads `VITE_BASE_PATH` (defaulting to `"/crop/"`).
- `.github/workflows/deploy.yml` builds on pushes to `main` with `VITE_BASE_PATH: /${{ github.event.repository.name }}/` and deploys `dist/` to GitHub Pages.
- In GitHub repository settings, set **Settings → Pages → Source** to **GitHub Actions**.
