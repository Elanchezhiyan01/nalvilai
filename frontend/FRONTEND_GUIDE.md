# Nalvilai (நல்விலை) — Frontend Architecture & Implementation Guide

## 1. Overview

**Nalvilai (நல்விலை · தமிழ்நாடு பயிர் விலை தகவல்)** is a frontend-only, mobile-first, bilingual (**Tamil** default / **English**) React + Vite web application built for Tamil Nadu farmers and agricultural data analysts.

It answers one core question:

> **Which nearby market gives the best effective price for a selected crop?**

All data is read from **4 static JSON files** in `public/data/` (exported from the companion ETL pipeline [Elanchezhiyan01/tamil-nadu-crop-price](https://github.com/Elanchezhiyan01/tamil-nadu-crop-price)), joined in the browser, and hosted as a static site for GitHub Pages. There is no backend API call, login, or database connection in the frontend.

---

## 2. Technology Stack

Defined in [package.json](file:///c:/Users/saran/OneDrive/projects/crop/package.json):

| Layer | Technology |
|---|---|
| UI Framework | `react` (`^19.3.1`), `react-dom` (`^19.3.1`) |
| Build Tool | `vite` (`^8.4.4`), `@vitejs/plugin-react` (`^6.3.1`) |
| Styling & Components | `tailwindcss` (`^4.3.5`), `@tailwindcss/vite` (`^4.3.5`), `@tamildesignsystem/react` (`^0.1.4`) |
| Routing | `react-router-dom` (`^7.18.7`) using `HashRouter` |
| Internationalization | `i18next` (`^27.2.13`), `react-i18next` (`^18.0.3`) |
| Maps | `leaflet` (`^1.9.4`), `react-leaflet` (`^5.0.0`) with OpenStreetMap tiles |
| Charts | `recharts` (`^3.11.3`) |
| Icons | `lucide-react` (`^1.92.0`) |
| Testing | Node.js built-in test runner (`node --test tests/*.test.mjs`) |

---

## 3. Folder Structure

```text
crop/
├── .github/workflows/deploy.yml   # GitHub Pages CI/CD build & deploy
├── public/data/                   # Static JSON data files consumed at runtime
│   ├── markets.json               # Master market directory (210 markets)
│   ├── commodities.json           # Crop catalog (79 crops)
│   ├── prices.json                # Daily wholesale price observations
│   └── metadata.json              # Snapshot freshness & coverage summary
├── exports/
│   └── tn_crop_dataset.xlsx       # Excel export of public/data/ for manual review
├── src/
│   ├── app/
│   │   ├── App.jsx                # Root shell: DataProvider, HashRouter, Header, Footer
│   │   └── routes.jsx             # All 10 Farmer & Analyst routes (lazy-loaded Analyst + Map)
│   ├── components/
│   │   ├── ChartTooltip.jsx       # Shared Recharts tooltip
│   │   ├── CropPromptCard.jsx     # Crop-first empty-state prompt with top-12 quick chips
│   │   ├── Disclaimer.jsx         # Mandatory bilingual estimate disclaimer
│   │   ├── EmptyState.jsx         # No-results state with filter reset
│   │   ├── ErrorState.jsx         # Load error state with retry button
│   │   ├── Filters.jsx            # Reusable Date/Crop/District/Market/Variety/Grade filters
│   │   ├── FreshnessBanner.jsx    # Snapshot freshness & test-data warning banner
│   │   ├── Header.jsx             # Sticky header, TubelightNavBar, mobile Sheet drawer
│   │   ├── Icons.jsx              # Lucide icon wrappers
│   │   ├── InfoTip.jsx            # Tap-to-open "ⓘ" helper for compact mobile hints
│   │   ├── LanguageSwitcher.jsx   # தமிழ் / EN toggle (persisted in localStorage)
│   │   ├── LoadingState.jsx       # Initial data-loading skeleton
│   │   ├── MetricsStrip.jsx       # KPI summary strip (3 or 4 columns)
│   │   ├── ModeToggle.jsx         # Farmer / Analyst mode switcher
│   │   ├── Pagination.jsx         # Table pagination controls
│   │   ├── PriceTable.jsx         # Desktop paginated table + mobile progressive cards
│   │   ├── ThemeToggle.jsx        # Light / dark theme toggle
│   │   ├── TubelightNavBar.jsx    # Desktop top pill nav & mobile bottom dock
│   │   └── ViewportToggle.jsx     # Temporary dev toggle for 400px mobile preview
│   ├── config/
│   │   └── defaults.js            # Centralized page sizes, limits, map & chart defaults
│   ├── context/
│   │   └── DataContext.jsx        # Loads data once on startup & provides retry state
│   ├── data/
│   │   ├── loadData.js            # Fetches the 4 JSON files using import.meta.env.BASE_URL
│   │   └── joins.js               # Left-joins prices with markets by market_id
│   ├── hooks/
│   │   └── useMobileViewport.js   # useMobileViewport (<=767px) & useCompactViewport (<=640px)
│   ├── i18n/
│   │   ├── index.js               # i18next setup (defaults to "ta", persisted in localStorage)
│   │   ├── localize.js            # Tamil/English name lookup, compact market names, bilingual search
│   │   ├── ta.json                # Tamil UI strings (including *Short keys for <=640px)
│   │   ├── en.json                # English UI strings (100% key parity with ta.json)
│   │   └── names.ta.json          # Tamil mappings for 79 crops, 36 districts, 210+ markets, varieties, grades
│   ├── pages/
│   │   ├── farmer/                # Dashboard, Prices, Compare, Calculator, MarketMap
│   │   └── analyst/               # Overview, Commodity, District, Trends, Quality
│   ├── styles/
│   │   ├── tamil-ds.css           # Tailwind v4 + @tamildesignsystem/react theme & Tamil typography
│   │   ├── tokens.css             # Semantic color, typography, spacing, radius, shadow tokens
│   │   └── global.css             # Layout, responsive breakpoints, cards, tables, charts
│   ├── utils/
│   │   ├── distance.js            # Haversine straight-line distanceKm()
│   │   ├── format.js              # formatINR, formatNumber, IST timestamps, staleness & sample checks
│   │   └── price.js               # Filtering, sorting, ranking, net return, district/quality summaries
│   └── main.jsx                   # Entry point (imports i18n, Leaflet CSS, styles, App)
├── tests/
│   ├── i18n.test.mjs              # Key parity, starter keys, Tamil localization & bilingual search tests
│   └── utils.test.mjs             # Calculator, Haversine, filtering, sorting, join & fixture checks
├── index.html                     # Loads Mukta Malar (400;500;700) & sets <html lang="ta">
└── vite.config.js                 # Configures base path (VITE_BASE_PATH || "/crop/")
```

---

## 4. How Data Is Loaded, Joined & Used

### 4.1 Startup Loading (`src/data/loadData.js` & `src/context/DataContext.jsx`)
1. On app mount, `DataContext` calls `loadData()` **once** (pages never fetch JSON files independently).
2. `loadData()` reads `import.meta.env.BASE_URL` so fetch URLs work both locally (`/crop/data/*.json`) and on GitHub Pages (`/<repo>/data/*.json`).
3. It fetches `metadata.json` with `{ cache: "no-cache" }`, then fetches `markets.json`, `commodities.json`, and `prices.json` in parallel via `Promise.all`.
4. `commodities` are sorted alphabetically. `dates` (descending) and `districts` (ascending) are derived dynamically.
5. `joinPricesWithMarkets(prices, markets)` in `src/data/joins.js` maps each `price` row to its `market` by `market_id`:
   - Matching rows become `{ ...market, ...price }`.
   - Unmatched `market_id` rows are safely skipped and counted in `unresolvedMarketRowsCount` (surfaced in `FreshnessBanner` without crashing).

### 4.2 Data Contracts (`public/data/*.json`)
- **`markets.json`:** `market_id`, `state`, `district`, `market_name`, `market_type` (`Uzhavar Sandhai` | `APMC` | `Regulated Market` | `Other` | `null`), `latitude`, `longitude`, `verification_status` (`verified` | `NEEDS_REVIEW`).
- **`commodities.json`:** `commodity`, `varieties[]`, `grades[]`, `observation_count`.
- **`prices.json`:** `price_id`, `market_id`, `arrival_date` (`YYYY-MM-DD`), `commodity`, `variety` (`string | null`), `grade` (`string | null`), `min_price` (`number | null`), `max_price` (`number | null`), `modal_price` (`number > 0`, INR per quintal where **1 quintal = 100 kg**), `unit` (`"per_quintal"`), `source_batch_id`.
- **`metadata.json`:** `schema_version`, `source_batch_id`, `price_unit`, `generated_at_utc`, `min_arrival_date`, `max_arrival_date`, `distinct_dates_count`, `total_price_observations`, `total_master_markets`, `verified_markets_count`, `active_markets_count`, `total_commodities`, `total_districts`, `historical_trends_supported`.

### 4.3 Current Augmented Sample Dataset
For local development and UI testing, `public/data/` currently holds a deterministic augmented fixture (`source_batch_id: "sample_dev_fixture_20261209"`):
- **210 markets** across **36 districts** sourced from `data/market_coordinates.json` and `scenario_a_v2.json` in the backend repo (**206 `verified`**, **4 `NEEDS_REVIEW`**, **164** active reporting markets, **2** non-reporting verified markets with `null` coordinates to test missing-coordinate handling).
- **79 crops** and **1,612 observations** across **7 dates** (`2026-12-03` to `2026-12-09`).
- Because `source_batch_id` starts with `sample_`, `isSampleFixture(metadata)` activates the **சோதனைத் தரவு** (Test data) warning in `FreshnessBanner`.

---

## 5. Application Routes & Pages

Routing uses `HashRouter` in [routes.jsx](file:///c:/Users/saran/OneDrive/projects/crop/src/app/routes.jsx) so direct URLs and refreshes work on GitHub Pages. `MarketMap` and all 5 Analyst pages are code-split via `React.lazy`.

### Farmer Mode (Default)
| Route | Component | Behavior |
|---|---|---|
| `/` | `Dashboard` | Starts with **no crop pre-selected** (`CropPromptCard`), shows top-12 quick crop chips + full 79-crop search/dropdown, highest/lowest/spread KPIs, horizontal Recharts bar chart, and top-paying markets table ranked by `modal_price`. |
| `/prices` | `Prices` | Filterable, sortable, paginated (`25`/page on desktop, progressive `5 + 10` cards on mobile) wholesale price table. On mobile, starts in idle discovery mode until a crop, district, or search term is chosen. |
| `/compare` | `Compare` | Side-by-side comparison of **2–5 markets** for a single selected crop, highlighting highest `modal_price`, calculating spread (`highest - lowest`), and offering opt-in browser geolocation (`Use my location`) with Haversine straight-line distance. |
| `/calculator` | `Calculator` | Estimates gross revenue (`quintals × modal_price`, converting `kg / 100`) and net return (`gross - transport - otherExpenses`) across up to 5 selected markets with per-market transport inputs, loss flagging, and the mandatory visible disclaimer. |
| `/map` | `MarketMap` | Interactive OpenStreetMap + React Leaflet `CircleMarker` map centered on Tamil Nadu (`[11.1, 78.65]`, zoom `7`). Plots **only** `verified` markets with non-null coordinates (never `NEEDS_REVIEW`). |

### Analyst Mode
| Route | Component | Behavior |
|---|---|---|
| `/analyst` | `Overview` | Data-derived KPIs (active/master markets, crops, districts, observations), district modal price spread bar chart, top crops by reporting markets, and summary table. |
| `/analyst/commodity` | `Commodity` | Min / modal / max price distribution chart and table across markets, varieties, and grades for a selected crop (never silently merges distinct varieties/grades). |
| `/analyst/district` | `District` | Per-district min, median, average, and max `modal_price` plus reporting market counts for a selected crop. |
| `/analyst/trends` | `Trends` | Renders a multi-date average `modal_price` line chart when `distinct_dates_count >= 2`, or displays **"போதுமான வரலாற்றுத் தரவு இல்லை" / "Insufficient Historical Data"** when `< 2` dates exist. |
| `/analyst/quality` | `Quality` | Master vs verified vs `NEEDS_REVIEW` vs reporting/non-reporting market counts, missing coordinates count, batch metadata, and paginated table of non-reporting markets. |

---

## 6. Core Business Rules (`src/utils/`)

Centralized in [price.js](file:///c:/Users/saran/OneDrive/projects/crop/src/utils/price.js), [distance.js](file:///c:/Users/saran/OneDrive/projects/crop/src/utils/distance.js), and [format.js](file:///c:/Users/saran/OneDrive/projects/crop/src/utils/format.js):

1. **Rank by `modal_price`:** All market rankings and comparisons use `modal_price` (never `min_price` or `max_price`).
2. **Preserve Variety & Grade Granularity:** Rows are unique per `(arrival_date, market_id, commodity, variety, grade)` and never silently merged.
3. **Null Handling:**
   - Null `min_price` or `max_price` renders as `—` (never `0`) and sorts last in ascending/descending order.
   - Null `variety` or `grade` renders as `குறிப்பிடப்படாதது` / `Unspecified` and is included when `"all"` is selected (or isolated via `UNSPECIFIED_FILTER`).
4. **Haversine Straight-Line Distance:** `distanceKm(lat1, lon1, lat2, lon2)` is requested only after tapping **"Use my location"** and is explicitly labeled as straight-line distance (never road distance).
5. **Freshness Check:** `isSnapshotStale()` compares `max_arrival_date` against current IST time (`> 48` hours triggers a non-blocking snapshot banner).

---

## 7. Internationalization (i18n) & Naming

- Configured in [src/i18n/index.js](file:///c:/Users/saran/OneDrive/projects/crop/src/i18n/index.js): defaults to **Tamil (`ta`)**, switches cleanly to **English (`en`)**, syncs `<html lang="...">`, and persists selection in `localStorage` (`tn_crop_lang`).
- `ta.json` and `en.json` maintain **100% key parity** (enforced by `tests/i18n.test.mjs`).
- [names.ta.json](file:///c:/Users/saran/OneDrive/projects/crop/src/i18n/names.ta.json) maps **79 crops**, **36 districts** (39 keys including spelling variants), **210+ markets** (224 keys), market types, varieties, and grades. Unmapped values fall back to English via `getLocalizedName()` in [localize.js](file:///c:/Users/saran/OneDrive/projects/crop/src/i18n/localize.js), and `matchesBilingualQuery()` lets crop search match both Tamil and English names.

---

## 8. Styling, Typography & Mobile Optimization (`≤ 640px`)

- **Font:** Google Font **Mukta Malar** (`400;500;700`) loaded in [index.html](file:///c:/Users/saran/OneDrive/projects/crop/index.html) and applied across `--font-ta`, `--font-sans`, `.font-tamil`, `.tamil-heading`, `.tamil-body`, and `.tamil-label` (`word-break: normal`, never `break-all`).
- **Responsive Copy & Layout:**
  - `useCompactViewport()` (`max-width: 640px`) switches buttons, badges, filter labels, pagination, and titles to concise `*Short` Tamil strings.
  - Subtitles and chart captions (`.brand-subtitle`, `.page-subtitle`, `.section-subtitle`, `.chart-caption`) are hidden at `≤ 640px`.
  - Mobile `FreshnessBanner` collapses into a single compact tap-to-expand bar (`சோதனைத் தரவு · டிச. 9 ⓘ`), and secondary hints (straight-line distance note, quintal conversion, other expenses help, map exclusions) sit behind tap-to-open `InfoTip` (`ⓘ`) popovers.
  - On mobile price cards, `₹ / குவிண்டால்` is shown once in the list header, and long wholesale market suffixes (`மொத்த விற்பனை சந்தை`) are trimmed with 2-line CSS clamping and tap-to-expand full names.
  - A temporary `ViewportToggle` button in the header lets developers preview the `400px` mobile layout on desktop.

---

## 9. Commands & Deployment

```bash
# Install dependencies
npm install

# Run local Vite dev server (default base: /crop/)
npm run dev

# Run unit tests (18 tests covering i18n, utils, and data consistency)
npm test

# Build production bundle into dist/
npm run build

# Preview production build locally
npm run preview
```

- **GitHub Pages CI/CD ([deploy.yml](file:///c:/Users/saran/OneDrive/projects/crop/.github/workflows/deploy.yml)):** Triggers on pushes to `main` (or manual `workflow_dispatch`), runs `npm ci` and `npm run build` with `VITE_BASE_PATH: /${{ github.event.repository.name }}/`, and deploys `dist/` using `actions/deploy-pages@v4`.
