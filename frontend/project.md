# Tamil Nadu Crop Price Dashboard --- Frontend Project Specification

## 1. Project Purpose

Build a complete, functional, mobile-first web application that helps
farmers in Tamil Nadu answer:

> **Which nearby market gives the best effective price for a selected
> crop?**

The application serves two audiences:

-   **Farmers (primary users):** find crop prices, compare markets,
    estimate net returns, and locate markets.
-   **Data analysts:** inspect price distributions, compare districts,
    review data coverage, and understand data quality.

This project is **frontend-only**. Implement the application using React
and Vite, with static JSON data files and deployment to GitHub Pages.

## 2. Source of Truth and Scope

The uploaded document **"Tamil Nadu Crop Price Dashboard: Frontend Build
Guide"** is the primary specification for this project. Follow its
requirements and business rules.

### In scope

-   Tamil Nadu only.
-   Daily wholesale market prices.
-   Farmer mode and analyst mode.
-   Ten application pages/routes.
-   Reading and joining four static JSON files.
-   Tamil and English interface support.
-   Market comparison and net-return calculations in the browser.
-   Verified-market map.
-   Analyst charts and data-quality views.
-   Responsive design, loading/error/empty states.
-   GitHub Pages deployment.

### Explicitly out of scope

-   Login, registration, or user accounts.
-   Price forecasting.
-   Weather features.
-   Buying or selling functionality.
-   States other than Tamil Nadu.
-   Building or modifying the backend.
-   Creating or connecting a database.
-   Calling private backend services from the frontend.

**Do not expand the product beyond this scope without explicit
approval.**

## 3. Non-negotiable Development Principle

Build a **working application, not a static UI prototype**.

Every visible control must have a meaningful function. Filters must
change the displayed data. Sorting must sort. Comparisons must calculate
from the selected rows. The calculator must calculate. Language
switching must translate the interface. Map markers must represent
eligible markets. Charts must be derived from loaded data.

Do not use hardcoded sample statistics to make screens appear populated.
The sample JSON is for development and testing; the real exported JSON
files will replace it later.

Do not fabricate market prices or present invented mock rows as real
prices.

## 4. Technology Stack

Use the following stack from the guide:

  Area                   Technology
  ---------------------- ------------------------------------------
  UI framework           React
  Build tool             Vite
  Language               JavaScript
  Routing                `react-router-dom` with `HashRouter`
  Internationalization   `i18next` and `react-i18next`
  Maps                   `leaflet` and `react-leaflet`
  Charts                 Recharts (suggested in the guide)
  Hosting                GitHub Pages
  Data                   Four static JSON files in `public/data/`

Install the dependencies:

``` bash
npm install react-router-dom react-i18next i18next leaflet react-leaflet recharts
```

Use a readable Tamil font such as **Noto Sans Tamil**. Import Leaflet's
stylesheet:

``` js
import "leaflet/dist/leaflet.css";
```

Use `CircleMarker` for map points to avoid the common marker-icon asset
issue in Vite.

## 5. Application Routes and Pages

Use `HashRouter` so direct navigation and refreshes work on GitHub
Pages.

### Farmer mode --- default

  -----------------------------------------------------------------------
  Route                   Page                    Required behaviour
  ----------------------- ----------------------- -----------------------
  `/`                     Farmer Dashboard        Quick crop search,
                                                  top-paying markets for
                                                  the selected crop,
                                                  highest/lowest price
                                                  cards, freshness
                                                  information

  `/prices`               Market Prices           Filterable and sortable
                                                  market-price table

  `/compare`              Market Comparison       Compare 2--5 markets
                                                  for one crop

  `/calculator`           Net Return Calculator   Estimate net return for
                                                  selected markets

  `/map`                  Market Map              Display verified
                                                  markets and
                                                  selected-crop modal
                                                  prices
  -----------------------------------------------------------------------

### Analyst mode

  -----------------------------------------------------------------------
  Route                   Page                    Required behaviour
  ----------------------- ----------------------- -----------------------
  `/analyst`              Analytics Overview      Dataset summary, top
                                                  crops by reporting
                                                  markets, district price
                                                  spread

  `/analyst/commodity`    Commodity Price         Min/modal/max price
                          Analysis                distribution across
                                                  markets, varieties, and
                                                  grades

  `/analyst/district`     District Comparison     District-level
                                                  statistics for one
                                                  selected crop

  `/analyst/trends`       Historical Trends       Show an
                                                  insufficient-data
                                                  message when fewer than
                                                  two dates exist

  `/analyst/quality`      Data Quality & Coverage Market verification,
                                                  reporting coverage, and
                                                  data-generation details
  -----------------------------------------------------------------------

Provide a clear Farmer / Analyst mode toggle in the top navigation. All
ten routes must work, including direct route access and refresh.

## 6. Data Files and Data Contracts

Place the four files here:

``` text
public/
  data/
    markets.json
    commodities.json
    prices.json
    metadata.json
```

The real export job is not yet available. Build and test against the
examples in the frontend guide. The backend owner may finalise exact
field names and row counts; keep data access centralised so changes can
be made in one place.

### 6.1 `markets.json` --- market directory

  -----------------------------------------------------------------------
  Field                   Type                    Meaning / rule
  ----------------------- ----------------------- -----------------------
  `market_id`             number                  Unique market key;
                                                  price rows refer to it

  `state`                 string                  `"Tamil Nadu"`

  `district`              string                  District name; use the
                                                  supplied spelling

  `market_name`           string                  Official market name;
                                                  display as supplied

  `market_type`           string or null          Uzhavar Sandhai, APMC,
                                                  Regulated Market, or
                                                  Other

  `latitude`              number or null          Coordinate; both
                                                  latitude and longitude
                                                  must be present or both
                                                  null

  `longitude`             number or null          Coordinate

  `verification_status`   string                  `"verified"` or
                                                  `"NEEDS_REVIEW"`
  -----------------------------------------------------------------------

The directory may contain all master markets, including markets marked
`NEEDS_REVIEW`. Keep those records available for coverage counts, but
**never show a `NEEDS_REVIEW` market on the map**. These markets have no
price rows.

### 6.2 `commodities.json` --- crop dropdown catalogue

  Field                 Type           Meaning
  --------------------- -------------- -----------------------------------
  `commodity`           string         Crop name matching `prices.json`
  `varieties`           string array   Available varieties for the crop
  `grades`              string array   Available grades for the crop
  `observation_count`   number         Number of price rows for the crop

Sort crop options alphabetically. Search should support Tamil and
English names.

### 6.3 `prices.json` --- daily price observations

  -----------------------------------------------------------------------
  Field                   Type                    Meaning / rule
  ----------------------- ----------------------- -----------------------
  `price_id`              number                  Unique row ID; use as
                                                  React key

  `market_id`             number                  Foreign key to
                                                  `markets.json`

  `arrival_date`          string (`YYYY-MM-DD`)   Date the price was
                                                  reported

  `commodity`             string                  Crop name

  `variety`               string or null          Null displays as
                                                  "Unspecified"

  `grade`                 string or null          Null displays as
                                                  "Unspecified"

  `min_price`             number or null          Lowest price; null
                                                  displays as `—`, never
                                                  as zero

  `max_price`             number or null          Highest price; null
                                                  displays as `—`, never
                                                  as zero

  `modal_price`           number                  Most common trading
                                                  price; always greater
                                                  than zero

  `unit`                  string                  Always `"per_quintal"`

  `source_batch_id`       string                  Export batch label
  -----------------------------------------------------------------------

Prices are Indian rupees per quintal. **One quintal = 100 kg.**

One row is unique for the combination:

`arrival_date + market_id + commodity + variety + grade`

Do not silently merge separate variety or grade rows.

### 6.4 `metadata.json` --- freshness and dataset coverage

Expected fields:

  Field                           Type
  ------------------------------- ---------------------
  `schema_version`                string
  `source_batch_id`               string
  `price_unit`                    string
  `generated_at_utc`              ISO-8601 string
  `min_arrival_date`              `YYYY-MM-DD` string
  `max_arrival_date`              `YYYY-MM-DD` string
  `distinct_dates_count`          number
  `total_price_observations`      number
  `total_master_markets`          number
  `verified_markets_count`        number
  `active_markets_count`          number
  `total_commodities`             number
  `total_districts`               number
  `historical_trends_supported`   boolean

Read dataset counts from metadata and loaded data. **Never hardcode the
guide's example counts** into the UI.

## 7. Data Loading and Joining

Create a central data layer, for example:

``` text
src/
  data/
    loadData.js
    joins.js
```

Use Vite's base path when requesting static JSON so the application
works when hosted under a GitHub Pages repository path.

``` js
const base = import.meta.env.BASE_URL;

async function get(name, options) {
  const response = await fetch(`${base}data/${name}.json`, options);
  if (!response.ok) {
    throw new Error(`Could not load ${name}`);
  }
  return response.json();
}

export async function loadData() {
  const metadata = await get("metadata", { cache: "no-cache" });

  const [markets, commodities, prices] = await Promise.all(
    ["markets", "commodities", "prices"].map((name) => get(name))
  );

  const marketsById = new Map(
    markets.map((market) => [market.market_id, market])
  );

  const rows = prices
    .map((price) => {
      const market = marketsById.get(price.market_id);
      return market ? { ...market, ...price } : null;
    })
    .filter(Boolean);

  return { metadata, markets, commodities, rows };
}
```

Treat this as the prescribed joining approach; add sensible validation
and error handling without changing the data contract.

### Data-loading requirements

-   Load the four JSON files once when the application starts.
-   Share the loaded data through React Context or an equivalent central
    state provider.
-   Do not fetch the same files independently from every page.
-   Provide loading, error, retry, and no-results states.
-   If a market reference cannot be resolved, do not crash the
    application; handle the invalid row safely.
-   Keep the data-loading layer isolated so the backend's eventual
    export format can be accommodated centrally.
-   Paginate large tables (for example, 50 rows per page). Do not render
    all 5,927 example observations in one table render.
-   The actual export may later split historical prices into
    rolling-window or monthly files. Keep the loading design easy to
    adapt; do not invent a splitting format now.

### Freshness behaviour

Always display:

-   `metadata.max_arrival_date`
-   `metadata.generated_at_utc`

If `max_arrival_date` is more than 48 hours older than the current date
in India, show a non-blocking freshness banner:

> Showing latest available snapshot from YYYY-MM-DD

The banner must not block use of the application.

## 8. Global Filters

Implement reusable filter components and consistent filter behaviour.

  -----------------------------------------------------------------------
  Filter                              Behaviour
  ----------------------------------- -----------------------------------
  Date                                Default to
                                      `metadata.max_arrival_date`. If
                                      only one date exists, show a
                                      read-only badge rather than a date
                                      picker

  Commodity                           Required on farmer views;
                                      alphabetical; searchable in Tamil
                                      and English

  District                            Populate from `markets.json`;
                                      narrow the available market list

  Market                              Single- or multi-select depending
                                      on the page

  Variety                             Optional; options depend on
                                      selected crop

  Grade                               Optional; options depend on
                                      selected crop
  -----------------------------------------------------------------------

Selecting **All** for variety or grade must include rows whose value is
null. Display null variety and grade values as **Unspecified**.

Filters must work on the actual loaded dataset. Do not build decorative,
non-functional filter controls.

## 9. Farmer Mode Functional Requirements

### 9.1 Dashboard

-   Provide a quick crop search/selection.
-   Show the top-paying markets for the selected crop using
    `modal_price`.
-   Show highest and lowest modal-price cards for the selected crop and
    date.
-   Include the freshness banner and latest-data information.
-   Respect the selected crop and any applicable filters.
-   Do not rank different crops against one another.

### 9.2 Market Prices

-   Display a table containing commodity, variety, grade, district,
    market, minimum price, maximum price, and modal price.
-   Support filtering and sorting.
-   Format prices as Indian rupees per quintal.
-   Display null min/max values as `—`.
-   Display null variety/grade as `Unspecified`.
-   Paginate the table.

### 9.3 Market Comparison

-   Compare **2 to 5 markets** side by side for one crop.

-   Variety and grade filters are optional.

-   Highlight the highest `modal_price`.

-   Calculate price spread as:

    `price spread = highest modal_price - lowest modal_price`

-   Only compare rows for the same selected crop, date, and applicable
    variety/grade selection.

-   Never rank across different crops.

-   Support the farmer's location for nearby-market context as described
    in Section 12.

### 9.4 Net Return Calculator

Use these formulas:

``` text
Gross revenue = quantity in quintals × modal price per quintal

Net return = gross revenue - transport cost - other expenses
```

Input requirements:

-   Accept quantity in quintals or kilograms.
-   Convert kilograms to quintals using `kg / 100`.
-   Let the farmer enter transport cost and other expenses.
-   Provide a separate transport-cost input for each compared market
    because transport costs differ by market.
-   Do not hardcode a per-kilometre transport rate.
-   Reject negative inputs and zero quantity.
-   A negative net return is valid; show it clearly as a loss.

Required calculation test:

-   Quantity: 500 kg = 5 quintals
-   Modal price: ₹1,750 per quintal
-   Gross revenue: ₹8,750
-   Transport cost: ₹600
-   Other expenses: ₹150
-   Expected net return: **₹8,000**

Show this mandatory disclaimer in both languages.

**English:**

> This is only an estimate based on reported wholesale modal prices. It
> is not a guaranteed profit. Actual returns depend on produce grade,
> mandi commission and cess, weight deductions and price changes.

**Tamil:**

> இது பதிவான மொத்த விற்பனை மாதிரி விலையின் அடிப்படையிலான மதிப்பீடு மட்டுமே. இது
> உறுதியான லாபம் அல்ல. விளைபொருளின் தரம், சந்தைக் கமிஷன் மற்றும் வரி, எடைக் கழிவு,
> விலை மாற்றங்கள் ஆகியவற்றைப் பொறுத்து உண்மையான வருமானம் மாறலாம்.

The disclaimer must remain visible and readable.

### 9.5 Market Map

-   Use React Leaflet and OpenStreetMap tiles.
-   Tile URL: `https://tile.openstreetmap.org/{z}/{x}/{y}.png`
-   Display attribution: `© OpenStreetMap contributors`.
-   Initial centre: `[11.1, 78.65]`.
-   Initial zoom: `7`.
-   Give the map container a fixed height.
-   Import `leaflet/dist/leaflet.css`.
-   Use `CircleMarker`.
-   Only show markets where `verification_status === "verified"` and
    both coordinates are non-null.
-   Show a popup with market name, district, market type, modal price,
    variety, and grade.
-   Marker prices must reflect the selected crop and applicable filters.
-   Do not place `NEEDS_REVIEW` markets on the map.

## 10. Analyst Mode Functional Requirements

### 10.1 Analytics Overview

Display data-derived summary cards for:

-   Active markets vs total master markets.
-   Crops.
-   Districts.
-   Price observations.

Also include:

-   Top crops by number of reporting markets.
-   Price spread by district.

Every figure and chart must be computed from the loaded data and/or
metadata. Do not hardcode the example figures.

### 10.2 Commodity Price Analysis

Show the distribution of minimum, modal, and maximum prices across
markets, varieties, and grades. Respect crop and other applicable
filters. Handle null min/max values correctly.

### 10.3 District Comparison

For one selected crop, show per district:

-   Minimum modal price.
-   Median or average modal price.
-   Maximum modal price.
-   Number of reporting markets.

Make the chosen central statistic (median or average) clear in the UI.
Derive all values from the filtered rows.

### 10.4 Historical Trends

-   Check the available distinct dates.
-   When `distinct_dates_count < 2`, show **"Insufficient Historical
    Data"**.
-   Never draw a one-date dataset as a trend line.
-   Only display a trend when at least two distinct dates are available.
-   Do not fabricate historical points or interpolate missing
    observations as if they were real.

### 10.5 Data Quality & Coverage

Show:

-   Total master markets.
-   Verified markets.
-   Markets needing review.
-   Markets reporting prices.
-   Markets without price rows, where derivable from the market
    directory and reporting markets.
-   `generated_at_utc`.

The guide's example values are 210 total, 206 verified, 4 needing
review, and 164 reporting. These are examples from the guide's dated
dataset, **not constants**. Always use current loaded data/metadata.

## 11. Business Rules --- Apply Everywhere

These rules are mandatory across all pages and shared calculations:

1.  Rank and compare markets by `modal_price`, never by `min_price` or
    `max_price`.
2.  Highest and lowest market for a crop means maximum and minimum
    `modal_price` for the selected crop, date, and optional
    variety/grade.
3.  If one market has several varieties or grades, show separate rows or
    let the user filter. Never merge them silently.
4.  Null `min_price` or `max_price` displays as `—`, never as zero.
5.  Null variety or grade displays as `Unspecified`.
6.  Only verified markets with both coordinates may appear on the map.
7.  Apply district filtering using the district field from the market
    directory after joining by `market_id`.
8.  One date of data is not a trend.
9.  All prices are INR per quintal unless the data contract is
    explicitly changed by the backend owner.
10. Do not present mock rows as genuine market observations.

Put reusable calculations and formatting in `src/utils/`, rather than
duplicating logic inside pages.

## 12. Nearby Markets and User Location

The main product question includes nearby markets. Location permission
must be requested only after the user explicitly taps **"Use my
location"**.

-   Do not request browser location automatically on page load.
-   If permission is refused or location is unavailable, let the user
    choose a district.
-   Show straight-line distance and label it clearly as straight-line
    distance; road distance will be longer.
-   Markets without coordinates have no distance.
-   Use the Haversine calculation:

``` js
export function distanceKm(lat1, lon1, lat2, lon2) {
  const radians = (degrees) => (degrees * Math.PI) / 180;

  const a =
    Math.sin(radians(lat2 - lat1) / 2) ** 2 +
    Math.cos(radians(lat1)) *
      Math.cos(radians(lat2)) *
      Math.sin(radians(lon2 - lon1) / 2) ** 2;

  return 6371 * 2 * Math.asin(Math.sqrt(a));
}
```

Do not describe straight-line distance as driving distance or road
distance.

## 13. Tamil and English Internationalisation

-   Default language: **Tamil**.
-   Secondary language: **English**.
-   Provide a visible language toggle.
-   Remember the user's selected language in `localStorage`.
-   Use `react-i18next` / `i18next`.
-   Keep translation strings in language files, for example
    `src/i18n/ta.json` and `src/i18n/en.json`.
-   Keep crop, district, and market Tamil names in a separate mapping
    file such as `src/i18n/names.ta.json`.
-   Names arrive in English. If a Tamil mapping is missing, fall back to
    the original English name.
-   Use a readable Tamil font and ensure Tamil text does not clip or
    overlap on mobile.

Starter translations supplied by the guide:

  Key             English                 Tamil
  --------------- ----------------------- ----------------------
  `dashboard`     Dashboard               முகப்பு
  `prices`        Market prices           சந்தை விலைகள்
  `compare`       Compare markets         சந்தைகளை ஒப்பிடுக
  `calculator`    Net return calculator   நிகர வருமானக் கணிப்பான்
  `map`           Market map              சந்தை வரைபடம்
  `crop`          Crop                    பயிர்
  `district`      District                மாவட்டம்
  `market`        Market                  சந்தை
  `variety`       Variety                 வகை
  `grade`         Grade                   தரம்
  `min_price`     Minimum price           குறைந்தபட்ச விலை
  `max_price`     Maximum price           அதிகபட்ச விலை
  `modal_price`   Modal price             மாதிரி விலை
  `per_quintal`   per quintal             ஒரு குவிண்டாலுக்கு
  `quantity`      Quantity                அளவு
  `transport`     Transport cost          போக்குவரத்துச் செலவு
  `expenses`      Other expenses          பிற செலவுகள்
  `unspecified`   Unspecified             குறிப்பிடப்படாதது
  `no_data`       No prices found         விலைகள் கிடைக்கவில்லை
  `retry`         Retry                   மீண்டும் முயற்சிக்கவும்

The guide notes that starter translations and the disclaimer should be
checked by a Tamil speaker. Do not claim that translations have been
professionally verified.

## 14. Visual Design and Usability

Use an agriculture-inspired green-and-white visual system:

  Token              Value
  ------------------ -----------
  Primary green      `#166534`
  Accent green       `#15803d`
  Light background   `#f0fdf4`
  Text               `#1d2b22`
  Warning            `#ca8a04`

Design requirements:

-   Mobile-first and responsive.
-   High contrast and readable typography.
-   Clear navigation between Farmer and Analyst modes.
-   Strong visual hierarchy for crop selection, price values, and market
    comparison.
-   Tables must remain usable on narrow screens; use responsive layouts
    or contained horizontal scrolling where appropriate.
-   Forms must have labels, validation feedback, and keyboard-accessible
    controls.
-   Loading, error, empty, and stale-data states must be visually clear.
-   Avoid decorative components that do not support a user task.
-   The application must be usable at a viewport width of **360 px**.

The theme is a functional design direction, not a reason to sacrifice
readability or usability.

## 15. Suggested Project Structure

Use a maintainable structure. The following is a suggested starting
point; adjust names when implementation needs justify it, while
preserving separation of concerns.

``` text
tn-crop-prices/
├── public/
│   └── data/
│       ├── markets.json
│       ├── commodities.json
│       ├── prices.json
│       └── metadata.json
├── src/
│   ├── app/
│   │   ├── App.jsx
│   │   └── routes.jsx
│   ├── components/
│   │   ├── Header.jsx
│   │   ├── ModeToggle.jsx
│   │   ├── LanguageToggle.jsx
│   │   ├── Filters.jsx
│   │   ├── PriceTable.jsx
│   │   ├── StatCard.jsx
│   │   ├── FreshnessBanner.jsx
│   │   ├── Disclaimer.jsx
│   │   ├── LoadingState.jsx
│   │   ├── ErrorState.jsx
│   │   ├── EmptyState.jsx
│   │   └── Pagination.jsx
│   ├── context/
│   │   └── DataContext.jsx
│   ├── data/
│   │   ├── loadData.js
│   │   └── joins.js
│   ├── i18n/
│   │   ├── index.js
│   │   ├── ta.json
│   │   ├── en.json
│   │   └── names.ta.json
│   ├── pages/
│   │   ├── farmer/
│   │   │   ├── Dashboard.jsx
│   │   │   ├── Prices.jsx
│   │   │   ├── Compare.jsx
│   │   │   ├── Calculator.jsx
│   │   │   └── MarketMap.jsx
│   │   └── analyst/
│   │       ├── Overview.jsx
│   │       ├── Commodity.jsx
│   │       ├── District.jsx
│   │       ├── Trends.jsx
│   │       └── Quality.jsx
│   ├── utils/
│   │   ├── price.js
│   │   ├── distance.js
│   │   └── format.js
│   ├── styles/
│   │   └── ...
│   └── main.jsx
├── .github/
│   └── workflows/
│       └── deploy.yml
├── index.html
├── package.json
├── package-lock.json
├── vite.config.js
└── README.md
```

## 16. GitHub Pages Deployment

Configure Vite's base path to match the repository name:

``` js
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  base: "/REPO-NAME/",
  plugins: [react()],
});
```

Replace `REPO-NAME` with the actual GitHub repository name. Do not leave
the placeholder in the final configuration.

In the GitHub repository settings, choose **Settings → Pages → GitHub
Actions** as the source.

Commit `package-lock.json`. Add `.github/workflows/deploy.yml`:

``` yaml
name: Deploy

on:
  push:
    branches: [main]
  workflow_dispatch:

permissions:
  contents: read
  pages: write
  id-token: write

jobs:
  deploy:
    runs-on: ubuntu-latest
    environment:
      name: github-pages
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 22
      - run: npm ci
      - run: npm run build
      - uses: actions/upload-pages-artifact@v3
        with:
          path: dist
      - uses: actions/deploy-pages@v4
```

### Frontend security

-   Never commit database addresses, passwords, private keys, or
    data.gov.in API keys.
-   Everything bundled into a frontend and every file in `public/` is
    publicly readable.
-   Public JSON must contain only market and price data intended for
    public display.
-   Do not attempt to connect directly to the private database.

## 17. Testing and Acceptance Criteria

Do not consider the project complete merely because it builds or looks
good. Verify real behaviour.

### Application and navigation

-   [ ] All ten pages render.
-   [ ] All ten routes work through in-app navigation.
-   [ ] Refreshing a route works on GitHub Pages.
-   [ ] Farmer / Analyst mode navigation works.
-   [ ] No broken links or dead-end controls.

### Data

-   [ ] All four sample JSON files load successfully.
-   [ ] Prices join to markets through `market_id`.
-   [ ] Missing or invalid market references are handled safely.
-   [ ] Null price, variety, and grade values display correctly.
-   [ ] Sample mock rows are visibly treated as test data during
    development and are not misrepresented as genuine observations.
-   [ ] Counts and summaries are data-derived, not hardcoded.
-   [ ] Tables paginate rather than rendering thousands of rows at once.

### Filters and prices

-   [ ] Crop, district, market, variety, and grade filters work where
    applicable.
-   [ ] "All" variety/grade selections include null values.
-   [ ] Sorting works.
-   [ ] Rankings use `modal_price`, not min/max price.
-   [ ] Separate variety/grade rows are not silently merged.
-   [ ] No-results selections show a useful empty state.

### Farmer features

-   [ ] Dashboard highest/lowest and top-market results respond to
    crop/date selection.
-   [ ] Comparison supports 2--5 markets for one crop.
-   [ ] Highest modal price and price spread are calculated correctly.
-   [ ] Calculator accepts kg and quintals.
-   [ ] Calculator rejects negative values and zero quantity.
-   [ ] Calculator test case returns exactly ₹8,000.
-   [ ] Negative net return is displayed as a loss.
-   [ ] Disclaimer is visible in Tamil and English.
-   [ ] Location is requested only after the user taps "Use my
    location".
-   [ ] District fallback works when location is denied/unavailable.
-   [ ] Distance is labelled straight-line distance.
-   [ ] Map excludes `NEEDS_REVIEW` markets and markets without both
    coordinates.

### Analyst features

-   [ ] Overview cards and charts use loaded data.
-   [ ] Commodity distribution reflects selected filters.
-   [ ] District statistics are calculated from the selected crop's
    rows.
-   [ ] Trends show "Insufficient Historical Data" when fewer than two
    dates exist.
-   [ ] One-date data is never drawn as a trend.
-   [ ] Quality and coverage figures reflect the loaded data.

### Internationalisation and responsive design

-   [ ] Tamil is the default language.
-   [ ] English toggle works.
-   [ ] Language selection persists in `localStorage`.
-   [ ] Missing Tamil crop/district/market mappings fall back to
    English.
-   [ ] Tamil text is readable and does not clip.
-   [ ] Layout is usable at 360 px wide.
-   [ ] Forms and navigation are keyboard accessible.

### Reliability and deployment

-   [ ] Loading state works.
-   [ ] Data-load error state works.
-   [ ] Retry button works.
-   [ ] Empty state works.
-   [ ] Stale-data banner appears when the latest date is more than 48
    hours old in India time.
-   [ ] `npm run build` succeeds.
-   [ ] GitHub Actions deployment succeeds.
-   [ ] The deployed site loads its JSON files from the correct GitHub
    Pages base path.

## 18. Backend Handover Dependencies --- Do Not Block Frontend Progress

The backend owner still needs to supply:

1.  Real exported JSON files.
2.  Confirmation of final field names and row count.
3.  The format for splitting large price history (rolling window or
    monthly files).
4.  Full Tamil names for crops, districts, and markets.

Until those are supplied:

-   Use the sample files from the guide.
-   Follow the data contracts in this document.
-   Keep data loading centralised and adaptable.
-   Fall back to English when a Tamil name is unavailable.
-   Do not invent backend endpoints, database access, or an export
    format.

The guide's sample dataset is dated **9 December 2026** and reports
5,927 price observations, 210 markets, 206 verified markets, 4 markets
needing review, 164 reporting markets, 79 crops, and 36 districts. These
are reference figures for that sample snapshot only. The live UI must
read the current values from its JSON data.

## 19. Instructions to the AI Development Agent

You are implementing the **frontend only** for this project. Treat this
file and the uploaded frontend guide as the requirements.

### Before implementation

1.  Inspect the existing repository before changing files.
2.  Preserve any working project setup and existing code that fits this
    specification.
3.  Identify the current branch, package manager, and existing scripts.
4.  Do not overwrite or remove user work without a clear reason.
5.  If the repository is empty, scaffold the React + Vite application
    using the stack above.

### While implementing

1.  Build in small, verifiable phases.
2.  Implement the shared data layer and application shell before
    page-specific features.
3.  Keep data calculations, filtering, joining, formatting, and distance
    logic reusable and testable.
4.  Make each page functional against the sample JSON data.
5.  Wire every control to real application state and behaviour.
6.  Use responsive layouts and accessible labels.
7.  Keep Tamil and English strings in translation resources; do not
    scatter hardcoded interface text across components.
8.  Handle nulls, missing data, stale data, loading, and failures
    deliberately.
9.  Do not fabricate data to fill charts or cards.
10. Do not implement backend, database, authentication, forecasting,
    weather, or trading features.
11. Do not expose secrets or private service configuration.
12. Keep the implementation compatible with static GitHub Pages hosting.

### After each phase

-   Run the available checks and build.
-   Fix errors before moving on.
-   Test the affected feature using the sample JSON.
-   Report what was implemented, what was tested, and what remains
    incomplete.
-   Do not claim a feature is complete unless its behaviour has been
    checked.

### Final delivery

Provide:

-   A working React + Vite frontend.
-   All ten functioning routes.
-   Functional farmer and analyst experiences.
-   Working filters, calculations, map, charts, and language toggle.
-   Sample JSON files in the expected location.
-   Responsive and accessible UI.
-   GitHub Pages configuration and deployment workflow.
-   A README explaining local development and deployment.
-   A concise completion report listing tests performed and any
    remaining backend-owner dependencies.

**Definition of done:** the application meets the acceptance checklist
in Section 17 using the sample data and can be deployed as a static
GitHub Pages site. A polished appearance alone is not completion.
