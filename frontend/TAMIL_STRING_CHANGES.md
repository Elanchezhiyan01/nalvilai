# Tamil String Changes (`src/i18n/ta.json`)

Every Tamil string added or changed during the mobile-first and data-first UI updates. All keys maintain 100% parity with `src/i18n/en.json`.

| Key | Old | New |
|---|---|---|
| `cropTile.bestAt` | *(new)* | `சிறந்த இடம்: {{market}}` |
| `cropTile.marketsCount` | *(new)* | `{{count}} சந்தைகள்` |
| `cropTile.perKg` | *(new)* | `₹{{price}}/கிலோ` |
| `farmer.dashboard.todaysBestTitle` | *(new)* | `இன்றைய சிறந்த விலைகள்` |
| `farmer.dashboard.todaysBestSubtitle` | *(new)* | `இன்றைய சிறந்த விலை · {{date}}` |
| `farmer.dashboard.priceDateLabel` | *(new)* | `விலை தேதி: {{date}}` |
| `farmer.prices.descriptionShort` | *(new)* | `மொத்த விலைகள் · {{date}}` |
| `farmer.prices.filterButton` | *(new)* | `வடிகட்டு` |
| `farmer.prices.applyFilters` | *(new)* | `முடிவுகளைக் காட்டு` |
| `farmer.prices.cropGridTitle` | *(new)* | `பயிர் வாரியாகக் காண்க` |
| `farmer.prices.cropGridSubtitle` | *(new)* | `சந்தைகளைக் காண பயிரைத் தொடுக · {{date}}` |
| `farmer.prices.allDistrictsChip` | *(new)* | `அனைத்தும்` |
| `farmer.prices.removeFilter` | *(new)* | `{{label}} நீக்கு` |
| `farmer.prices.backToCrops` | *(new)* | `அனைத்து பயிர்களும்` |
| `analyst.overview.topDistrictsTitle` | *(new)* | `அறிக்கை சந்தைகள் அதிகமுள்ள முதல் 10 மாவட்டங்கள்` |
| `analyst.overview.topDistrictsSubtitle` | *(new)* | `மாவட்டம் வாரியான தனித்துவமான அறிக்கை சந்தைகள்` |

## Market Name Shortening (`src/i18n/localize.js`)

| Function | Old | New |
|---|---|---|
| `getCompactMarketName` | Strips `மொத்த விற்பனை சந்தை` / `Wholesale Market` | Also strips `உழவர் சந்தை` / `Uzhavar Sandhai` |
