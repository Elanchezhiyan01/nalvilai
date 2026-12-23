import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { joinPricesWithMarkets } from "../src/data/joins.js";
import { distanceKm } from "../src/utils/distance.js";
import {
  formatINR,
  getQuintalUnit,
  formatPricePerQuintal,
  formatNumber,
  formatDateDisplay,
  formatUtcTimestamp,
  isSnapshotStale,
  isSampleFixture,
} from "../src/utils/format.js";
import {
  formatKgRate,
  buildHeroData,
} from "../src/utils/heroData.js";
import {
  UNSPECIFIED_FILTER,
  filterPriceRows,
  getMatchingCommodityDateRows,
  getScopedDistrictList,
  hasNarrowingFilter,
  sortPriceRows,
  rankMarketsByModalPrice,
  calculateComparisonSummary,
  calculateNetReturn,
  summarizeByDistrict,
  summarizeCommodityDistribution,
  getQualityCoverage,
  cropSummaries,
} from "../src/utils/price.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const dataDir = path.resolve(__dirname, "../public/data");

function readJson(fileName) {
  return JSON.parse(fs.readFileSync(path.join(dataDir, fileName), "utf8"));
}

test("calculateNetReturn matches the ₹8,000 specification test case", () => {
  const result = calculateNetReturn({
    quantity: 500,
    unit: "kg",
    modalPrice: 1750,
    transportCost: 600,
    otherExpenses: 150,
  });

  assert.equal(result.valid, true);
  assert.deepEqual(result.errors, []);
  assert.equal(result.quintals, 5);
  assert.equal(result.grossRevenue, 8750);
  assert.equal(result.netReturn, 8000);
  assert.equal(result.isLoss, false);
});

test("calculateNetReturn handles quintals, rejects zero/negative inputs, and flags negative net return as loss", () => {
  const inQuintals = calculateNetReturn({
    quantity: 2.5,
    unit: "quintal",
    modalPrice: 2000,
    transportCost: 300,
    otherExpenses: 200,
  });
  assert.equal(inQuintals.valid, true);
  assert.equal(inQuintals.quintals, 2.5);
  assert.equal(inQuintals.grossRevenue, 5000);
  assert.equal(inQuintals.netReturn, 4500);
  assert.equal(inQuintals.isLoss, false);

  const lossResult = calculateNetReturn({
    quantity: 100,
    unit: "kg",
    modalPrice: 1000,
    transportCost: 900,
    otherExpenses: 350,
  });
  assert.equal(lossResult.valid, true);
  assert.equal(lossResult.netReturn, -250);
  assert.equal(lossResult.isLoss, true);

  const zeroQty = calculateNetReturn({
    quantity: 0,
    unit: "kg",
    modalPrice: 1750,
    transportCost: 0,
    otherExpenses: 0,
  });
  assert.equal(zeroQty.valid, false);
  assert.ok(zeroQty.errors.includes("quantity"));

  const negativeInputs = calculateNetReturn({
    quantity: -5,
    unit: "quintal",
    modalPrice: 1750,
    transportCost: -100,
    otherExpenses: -50,
  });
  assert.equal(negativeInputs.valid, false);
  assert.deepEqual(
    negativeInputs.errors.sort(),
    ["otherExpenses", "quantity", "transportCost"]
  );
});

test("formatINR displays null/undefined/NaN as em-dash and formats valid amounts in INR", () => {
  assert.equal(formatINR(null), "—");
  assert.equal(formatINR(undefined), "—");
  assert.equal(formatINR(Number.NaN), "—");
  assert.equal(formatINR(""), "—");
  assert.equal(formatINR(1750), "₹1,750");
  assert.equal(formatINR(8000), "₹8,000");
  assert.equal(formatINR(0), "₹0");
  assert.equal(formatNumber(12500, "en"), "12,500");
  assert.equal(formatNumber(null, "ta"), "—");
  assert.match(formatDateDisplay("2026-12-09", "en"), /2026/);
  assert.match(formatUtcTimestamp("2026-12-09T11:30:00Z", "en"), /IST$/);
});

test("filterPriceRows includes null variety/grade on 'all' and isolates nulls on UNSPECIFIED_FILTER", () => {
  const sampleRows = [
    {
      price_id: 1,
      market_id: 101,
      district: "Chennai",
      arrival_date: "2026-12-09",
      commodity: "Onion",
      variety: "Big",
      grade: "FAQ",
      modal_price: 2700,
    },
    {
      price_id: 2,
      market_id: 101,
      district: "Chennai",
      arrival_date: "2026-12-09",
      commodity: "Onion",
      variety: "Small (Sambar)",
      grade: "FAQ",
      modal_price: 4200,
    },
    {
      price_id: 3,
      market_id: 107,
      district: "Tiruchirappalli",
      arrival_date: "2026-12-09",
      commodity: "Onion",
      variety: null,
      grade: null,
      modal_price: 2550,
    },
  ];

  const allOnions = filterPriceRows(sampleRows, {
    date: "2026-12-09",
    commodity: "Onion",
    variety: "all",
    grade: "all",
  });
  assert.equal(allOnions.length, 3);

  const onlyUnspecifiedVariety = filterPriceRows(sampleRows, {
    commodity: "Onion",
    variety: UNSPECIFIED_FILTER,
  });
  assert.equal(onlyUnspecifiedVariety.length, 1);
  assert.equal(onlyUnspecifiedVariety[0].price_id, 3);

  const chennaiRows = filterPriceRows(sampleRows, {
    commodity: "Onion",
    district: "Chennai",
  });
  assert.equal(chennaiRows.length, 2);
});

test("separate variety/grade rows are preserved and ranked by modal_price", () => {
  const rows = [
    {
      price_id: 18,
      market_id: 101,
      market_name: "Koyambedu Wholesale Market",
      district: "Chennai",
      commodity: "Onion",
      variety: "Big",
      grade: "FAQ",
      min_price: 2400,
      max_price: 5000,
      modal_price: 2700,
      arrival_date: "2026-12-09",
    },
    {
      price_id: 19,
      market_id: 101,
      market_name: "Koyambedu Wholesale Market",
      district: "Chennai",
      commodity: "Onion",
      variety: "Small (Sambar)",
      grade: "FAQ",
      min_price: 3800,
      max_price: 4600,
      modal_price: 4200,
      arrival_date: "2026-12-09",
    },
  ];

  const ranked = rankMarketsByModalPrice(rows);
  assert.equal(ranked.length, 2);
  assert.equal(ranked[0].price_id, 19);
  assert.equal(ranked[1].price_id, 18);

  const dist = summarizeCommodityDistribution(rows);
  assert.equal(dist.length, 2);
  assert.notEqual(dist[0].variety, dist[1].variety);
});

test("calculateComparisonSummary calculates highest, lowest, spread, and tied highest IDs", () => {
  const summary = calculateComparisonSummary([
    { price_id: 1, modal_price: 1850 },
    { price_id: 2, modal_price: 1950 },
    { price_id: 3, modal_price: 1650 },
    { price_id: 4, modal_price: 1950 },
  ]);

  assert.equal(summary.highestModal, 1950);
  assert.equal(summary.lowestModal, 1650);
  assert.equal(summary.priceSpread, 300);
  assert.deepEqual(summary.highestPriceIds, [2, 4]);

  const empty = calculateComparisonSummary([]);
  assert.equal(empty.highestModal, null);
  assert.equal(empty.priceSpread, null);
});

test("distanceKm computes Haversine straight-line distance and returns null on missing coords", () => {
  const chennaiToMadurai = distanceKm(13.0706, 80.1945, 9.9462, 78.1558);
  assert.ok(chennaiToMadurai > 400 && chennaiToMadurai < 440);
  assert.equal(distanceKm(13.0706, 80.1945, null, 78.1558), null);
  assert.equal(distanceKm(null, null, 9.9462, 78.1558), null);
  assert.equal(distanceKm(13.0706, Number.NaN, 9.9462, 78.1558), null);
});

test("isSnapshotStale checks >48h difference against current date/time in IST", () => {
  // Same IST day -> not stale
  assert.equal(
    isSnapshotStale("2026-12-09", new Date("2026-12-09T12:00:00+05:30")),
    false
  );
  // 47h 59m later -> not stale
  assert.equal(
    isSnapshotStale("2026-12-09", new Date("2026-12-10T23:59:00+05:30")),
    false
  );
  // Exactly 48h -> not stale (>48h required)
  assert.equal(
    isSnapshotStale("2026-12-09", new Date("2026-12-11T00:00:00+05:30")),
    false
  );
  // 48h 1m later in IST (2026-12-10T18:31:00Z = 2026-12-11T00:01:00+05:30) -> stale
  assert.equal(
    isSnapshotStale("2026-12-09", new Date("2026-12-10T18:31:00Z")),
    true
  );
  assert.equal(isSnapshotStale(null, new Date("2026-12-15T00:00:00Z")), false);
});

test("joinPricesWithMarkets handles missing market_id safely without crashing", () => {
  const markets = [
    {
      market_id: 101,
      district: "Chennai",
      market_name: "Koyambedu Wholesale Market",
      verification_status: "verified",
    },
  ];
  const prices = [
    { price_id: 1, market_id: 101, commodity: "Onion", modal_price: 2700 },
    { price_id: 2, market_id: 999, commodity: "Onion", modal_price: 2500 },
    { price_id: 3, market_id: null, commodity: "Tomato", modal_price: 1800 },
  ];

  const { rows, unresolvedMarketRowsCount } = joinPricesWithMarkets(
    prices,
    markets
  );

  assert.equal(rows.length, 1);
  assert.equal(rows[0].district, "Chennai");
  assert.equal(unresolvedMarketRowsCount, 2);
});

test("sortPriceRows, summarizeByDistrict, and getQualityCoverage derive accurate summaries", () => {
  const markets = readJson("markets.json");
  const prices = readJson("prices.json");
  const metadata = readJson("metadata.json");
  const { rows } = joinPricesWithMarkets(prices, markets);

  const sortedAsc = sortPriceRows(
    filterPriceRows(rows, { commodity: "Tomato" }),
    "min_price",
    "asc"
  );
  // Null min_price row sorts last even in ascending order
  assert.equal(sortedAsc[sortedAsc.length - 1].min_price, null);

  const tomatoRows = filterPriceRows(rows, { commodity: "Tomato" });
  const districtStats = summarizeByDistrict(tomatoRows);
  assert.ok(districtStats.length > 0);
  const firstDistrict = districtStats[0];
  const expectedDistrictModals = tomatoRows
    .filter((r) => r.district === firstDistrict.district)
    .map((r) => r.modal_price)
    .sort((a, b) => a - b);
  assert.equal(firstDistrict.minModal, expectedDistrictModals[0]);
  assert.equal(
    firstDistrict.maxModal,
    expectedDistrictModals[expectedDistrictModals.length - 1]
  );

  const coverage = getQualityCoverage(markets, rows);
  assert.equal(coverage.total, 210);
  assert.equal(coverage.verified, metadata.verified_markets_count);
  assert.equal(coverage.needsReview, 4);
  assert.equal(coverage.reportingMarkets, metadata.active_markets_count);
  assert.equal(coverage.nonReportingMarkets.length, 46);
  assert.equal(coverage.verifiedNonReportingMarkets.length, 42);
  assert.equal(coverage.missingCoordsCount, 2);
});

test("sample development fixtures in public/data/ are internally consistent", () => {
  const markets = readJson("markets.json");
  const commodities = readJson("commodities.json");
  const prices = readJson("prices.json");
  const metadata = readJson("metadata.json");

  assert.equal(isSampleFixture(metadata), true);

  const { rows, unresolvedMarketRowsCount } = joinPricesWithMarkets(
    prices,
    markets
  );
  assert.equal(unresolvedMarketRowsCount, 0);
  assert.equal(rows.length, prices.length);

  // Verify metadata counts match actual files
  const distinctDates = new Set(prices.map((p) => p.arrival_date));
  const activeMarkets = new Set(prices.map((p) => p.market_id));
  const verifiedMarkets = markets.filter(
    (m) => m.verification_status === "verified"
  );
  const needsReviewMarkets = markets.filter(
    (m) => m.verification_status === "NEEDS_REVIEW"
  );
  const distinctDistricts = new Set(markets.map((m) => m.district));

  assert.equal(metadata.total_price_observations, prices.length);
  assert.equal(metadata.total_master_markets, markets.length);
  assert.equal(metadata.verified_markets_count, verifiedMarkets.length);
  assert.equal(metadata.active_markets_count, activeMarkets.size);
  assert.equal(metadata.total_commodities, commodities.length);
  assert.equal(metadata.total_districts, distinctDistricts.size);
  assert.equal(metadata.distinct_dates_count, distinctDates.size);
  assert.equal(metadata.historical_trends_supported, distinctDates.size >= 2);
  assert.equal(metadata.source_batch_id, "sample_dev_fixture_20261209");

  // Verify market requirements: >=1 verified missing coords, >=2 NEEDS_REVIEW without rows, >=1 verified without rows
  assert.ok(
    verifiedMarkets.some((m) => m.latitude === null && m.longitude === null)
  );
  assert.ok(needsReviewMarkets.length >= 2);
  for (const nr of needsReviewMarkets) {
    assert.equal(activeMarkets.has(nr.market_id), false);
  }
  assert.ok(verifiedMarkets.some((m) => !activeMarkets.has(m.market_id)));

  // Verify commodities sorted alphabetically and exact observation_count, varieties, grades
  const commodityNames = commodities.map((c) => c.commodity);
  assert.deepEqual(
    commodityNames,
    [...commodityNames].sort((a, b) => a.localeCompare(b))
  );

  for (const entry of commodities) {
    const matching = prices.filter((p) => p.commodity === entry.commodity);
    assert.equal(entry.observation_count, matching.length);
    const actualVarieties = Array.from(
      new Set(matching.map((p) => p.variety).filter(Boolean))
    ).sort();
    const actualGrades = Array.from(
      new Set(matching.map((p) => p.grade).filter(Boolean))
    ).sort();
    assert.deepEqual([...entry.varieties].sort(), actualVarieties);
    assert.deepEqual([...entry.grades].sort(), actualGrades);
  }

  // Verify price fixture invariants
  assert.ok(prices.some((p) => p.modal_price === 1750));
  assert.ok(prices.some((p) => p.variety === null && p.grade === null));
  assert.ok(prices.some((p) => p.min_price === null && p.max_price === null && p.modal_price > 0));

  // Verify unique key (arrival_date + market_id + commodity + variety + grade) and multiple variety/grade rows for same market+commodity
  const uniqueKeys = new Set();
  const marketCommodityCounts = new Map();
  for (const row of prices) {
    const key = `${row.arrival_date}|${row.market_id}|${row.commodity}|${row.variety ?? ""}|${row.grade ?? ""}`;
    assert.equal(uniqueKeys.has(key), false, `Duplicate key: ${key}`);
    uniqueKeys.add(key);

    const mcKey = `${row.market_id}|${row.commodity}`;
    marketCommodityCounts.set(mcKey, (marketCommodityCounts.get(mcKey) ?? 0) + 1);
  }
  assert.ok(
    Array.from(marketCommodityCounts.values()).some((count) => count > 1)
  );
});

test("hasNarrowingFilter ignores date-only state and detects any narrowing facet", () => {
  assert.equal(hasNarrowingFilter({}), false);
  assert.equal(
    hasNarrowingFilter({
      date: "2026-12-09",
      commodity: "all",
      district: "all",
      marketId: "all",
      variety: "all",
      grade: "all",
      search: "   ",
    }),
    false
  );

  assert.equal(hasNarrowingFilter({ commodity: "Onion" }), true);
  assert.equal(hasNarrowingFilter({ district: "Madurai" }), true);
  assert.equal(hasNarrowingFilter({ marketId: "101" }), true);
  assert.equal(hasNarrowingFilter({ variety: "Poovan" }), true);
  assert.equal(hasNarrowingFilter({ grade: UNSPECIFIED_FILTER }), true);
  assert.equal(hasNarrowingFilter({ search: "வெங்காயம்" }), true);
});

test("filterPriceRows matches bilingual search queries across crop, market, and district", () => {
  const sample = [
    {
      price_id: 1,
      market_id: 101,
      arrival_date: "2026-12-09",
      commodity: "Banana",
      district: "Chennai",
      market_name: "Koyambedu Wholesale Market",
    },
    {
      price_id: 2,
      market_id: 104,
      arrival_date: "2026-12-09",
      commodity: "Onion",
      district: "Coimbatore",
      market_name: "Pollachi Market",
    },
    {
      price_id: 3,
      market_id: 115,
      arrival_date: "2026-12-09",
      commodity: "Tomato",
      district: "Tirunelveli",
      market_name: "Nainarkulam Wholesale Market",
    },
  ];

  // English market match
  assert.deepEqual(
    filterPriceRows(sample, { search: "pollachi" }).map((r) => r.price_id),
    [2]
  );

  // Tamil crop match
  assert.deepEqual(
    filterPriceRows(sample, { search: "வெங்காயம்" }).map((r) => r.price_id),
    [2]
  );

  // Tamil district match
  assert.deepEqual(
    filterPriceRows(sample, { search: "திருநெல்வேலி" }).map((r) => r.price_id),
    [3]
  );

  // Tamil market match
  assert.deepEqual(
    filterPriceRows(sample, { search: "கோயம்பேடு" }).map((r) => r.price_id),
    [1]
  );
});

test("cropSummaries computes best row, distinct marketCount, and avg modal_price sorted by marketCount desc", () => {
  const sample = [
    { price_id: 1, market_id: 101, market_name: "A Market", arrival_date: "2026-12-08", commodity: "Tomato", modal_price: 9000 },
    { price_id: 2, market_id: 101, market_name: "A Market", arrival_date: "2026-12-09", commodity: "Tomato", modal_price: 1800 },
    { price_id: 3, market_id: 102, market_name: "B Market", arrival_date: "2026-12-09", commodity: "Tomato", modal_price: 2200 },
    { price_id: 4, market_id: 103, market_name: "C Market", arrival_date: "2026-12-09", commodity: "Tomato", modal_price: 2000 },
    { price_id: 5, market_id: 101, market_name: "A Market", arrival_date: "2026-12-09", commodity: "Onion", variety: "Big", modal_price: 2700 },
    { price_id: 6, market_id: 101, market_name: "A Market", arrival_date: "2026-12-09", commodity: "Onion", variety: "Small", modal_price: 4200 },
    { price_id: 7, market_id: 102, market_name: "B Market", arrival_date: "2026-12-09", commodity: "Onion", variety: "Big", modal_price: 3000 },
  ];

  // Defaults to latest date (2026-12-09)
  const latest = cropSummaries(sample);
  assert.equal(latest.length, 2);
  assert.equal(latest[0].commodity, "Tomato");
  assert.equal(latest[0].date, "2026-12-09");
  assert.equal(latest[0].marketCount, 3);
  assert.equal(latest[0].bestRow.price_id, 3);
  assert.equal(latest[0].avgModal, 2000);

  assert.equal(latest[1].commodity, "Onion");
  assert.equal(latest[1].marketCount, 2);
  assert.equal(latest[1].observationCount, 3);
  assert.equal(latest[1].bestRow.price_id, 6);
  assert.equal(latest[1].avgModal, 3300);

  // Explicit older date
  const older = cropSummaries(sample, "2026-12-08");
  assert.equal(older.length, 1);
  assert.equal(older[0].commodity, "Tomato");
  assert.equal(older[0].bestRow.modal_price, 9000);

  // Empty input
  assert.deepEqual(cropSummaries([]), []);
});

test("getQuintalUnit and formatPricePerQuintal output full Quintal units with no abbreviations", () => {
  assert.equal(getQuintalUnit("en"), "Quintal");
  assert.equal(getQuintalUnit("ta"), "குவிண்டால்");
  assert.equal(formatPricePerQuintal(1900, "en"), "₹1,900 / Quintal");
  assert.equal(formatPricePerQuintal(1900, "ta"), "₹1,900 / குவிண்டால்");
  assert.equal(formatPricePerQuintal(null, "en"), "—");
  assert.equal(formatPricePerQuintal(undefined, "ta"), "—");
  assert.equal(formatPricePerQuintal(NaN, "ta"), "—");
});

test("getScopedDistrictList narrows districts to active crop/date and falls back to markets", () => {
  const markets = [
    { market_id: 1, district: "Coimbatore" },
    { market_id: 2, district: "Chennai" },
    { market_id: 3, district: "Madurai" },
  ];
  const rows = [
    { commodity: "Cashewnuts", arrival_date: "2026-12-09", district: "Coimbatore" },
    { commodity: "Cashewnuts", arrival_date: "2026-12-08", district: "Madurai" },
    { commodity: "Tomato", arrival_date: "2026-12-09", district: "Chennai" },
  ];

  assert.deepEqual(
    getScopedDistrictList({
      rows,
      markets,
      commodity: "Cashewnuts",
      date: "2026-12-09",
      showDate: true,
    }),
    ["Coimbatore"]
  );

  assert.deepEqual(
    getScopedDistrictList({
      rows,
      markets,
      commodity: "Cashewnuts",
      date: "2026-12-09",
      showDate: false,
    }),
    ["Coimbatore", "Madurai"]
  );

  assert.deepEqual(
    getMatchingCommodityDateRows(rows, "Tomato", "2026-12-09", true).map(
      (r) => r.district
    ),
    ["Chennai"]
  );

  assert.deepEqual(
    getScopedDistrictList({
      rows: [],
      markets,
      commodity: "Cashewnuts",
      date: "2026-12-09",
    }),
    ["Chennai", "Coimbatore", "Madurai"]
  );
});

test("formatKgRate formats whole and one-decimal kg rates and renders null as em-dash", () => {
  assert.equal(formatKgRate(2400), "24");
  assert.equal(formatKgRate(2450), "24.5");
  assert.equal(formatKgRate(2454), "24.5");
  assert.equal(formatKgRate(null), "—");
  assert.equal(formatKgRate(undefined), "—");
  assert.equal(formatKgRate(NaN), "—");
});

test("buildHeroData ranks by modal_price on latest crop date and falls back on empty crop", () => {
  const commodities = [
    { commodity: "Tomato", observation_count: 10 },
    { commodity: "Onion", observation_count: 8 },
    { commodity: "GhostCrop", observation_count: 1 },
  ];
  const rows = [
    { price_id: 1, commodity: "Tomato", arrival_date: "2026-12-08", market_name: "Koyambedu Wholesale Market", modal_price: 9000 },
    { price_id: 2, commodity: "Tomato", arrival_date: "2026-12-09", market_name: "Pollachi", modal_price: 2100 },
    { price_id: 3, commodity: "Tomato", arrival_date: "2026-12-09", market_name: "Koyambedu Wholesale Market", modal_price: 2450 },
    { price_id: 4, commodity: "Onion", arrival_date: "2026-12-09", market_name: "Madurai", modal_price: 3100 },
  ];

  const tomatoHero = buildHeroData(rows, commodities, "Tomato", "en");
  assert.equal(tomatoHero.cropKey, "Tomato");
  assert.equal(tomatoHero.latestDate, "2026-12-09");
  assert.equal(tomatoHero.pricePerQuintal, 2450);
  assert.equal(tomatoHero.pricePerKgText, "24.5");
  assert.equal(tomatoHero.bestMarketShort, "Koyambedu");
  assert.equal(tomatoHero.marketRows.length, 2);
  assert.equal(tomatoHero.otherCrops[0].commodity, "Onion");

  const fallbackHero = buildHeroData(rows, commodities, "GhostCrop", "en");
  assert.equal(fallbackHero.cropKey, "Tomato");
  assert.equal(fallbackHero.pricePerKgText, "24.5");
});
