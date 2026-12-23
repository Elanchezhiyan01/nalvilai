import { joinPricesWithMarkets } from "./joins.js";

function getBaseUrl() {
  if (typeof import.meta !== "undefined" && import.meta.env?.BASE_URL) {
    return import.meta.env.BASE_URL;
  }
  return "/";
}

async function getJson(name, options, version) {
  const base = getBaseUrl();
  const normalizedBase = base.endsWith("/") ? base : `${base}/`;
  const query = version ? `?v=${encodeURIComponent(version)}` : "";
  const response = await fetch(`${normalizedBase}data/${name}.json${query}`, options);

  if (!response.ok) {
    throw new Error(`Could not load ${name} (${response.status})`);
  }

  return response.json();
}

async function getJsonOrNull(name, options, version) {
  const base = getBaseUrl();
  const normalizedBase = base.endsWith("/") ? base : `${base}/`;
  const query = version ? `?v=${encodeURIComponent(version)}` : "";
  try {
    const response = await fetch(`${normalizedBase}data/${name}.json${query}`, options);
    if (!response.ok) return null;
    const contentType = response.headers?.get?.("content-type") || "";
    if (contentType && !contentType.includes("json")) return null;
    return await response.json();
  } catch {
    return null;
  }
}

function adaptExportedSnapshot(manifest, marketsDoc, pricesDoc) {
  const rawMarkets = Array.isArray(marketsDoc?.markets) ? marketsDoc.markets : [];
  const rawPrices = Array.isArray(pricesDoc?.prices) ? pricesDoc.prices : [];

  const marketKeyToId = new Map();
  const safeMarkets = rawMarkets.map((m, idx) => {
    const id = idx + 1;
    if (m.market_key) {
      marketKeyToId.set(m.market_key, id);
    }
    return {
      market_id: id,
      market_key: m.market_key,
      state: m.state || "Tamil Nadu",
      district: m.district || "",
      market_name: m.market_name || "",
      market_type: m.market_type ?? null,
      latitude: Number.isFinite(Number(m.latitude)) ? Number(m.latitude) : null,
      longitude: Number.isFinite(Number(m.longitude)) ? Number(m.longitude) : null,
      verification_status: "verified",
    };
  });

  const normalizedPrices = rawPrices.map((p, idx) => ({
    price_id: idx + 1,
    market_id: marketKeyToId.get(p.market_key) ?? null,
    arrival_date: p.arrival_date || pricesDoc?.arrival_date || "",
    commodity: p.commodity || "",
    variety: p.variety ?? null,
    grade: p.grade ?? null,
    min_price: p.min_price ?? null,
    max_price: p.max_price ?? null,
    modal_price: p.modal_price,
    unit: p.unit || "per_quintal",
    source_batch_id: `export_${manifest?.date_range?.latest_arrival_date || "latest"}`,
  }));

  const commodityMap = new Map();
  const activeMarketIds = new Set();
  for (const row of normalizedPrices) {
    if (row.market_id != null) activeMarketIds.add(row.market_id);
    if (!row.commodity) continue;
    if (!commodityMap.has(row.commodity)) {
      commodityMap.set(row.commodity, {
        varieties: new Set(),
        grades: new Set(),
        count: 0,
      });
    }
    const bucket = commodityMap.get(row.commodity);
    bucket.count += 1;
    if (row.variety) bucket.varieties.add(row.variety);
    if (row.grade) bucket.grades.add(row.grade);
  }

  const safeCommodities = Array.from(commodityMap.entries())
    .map(([commodity, stats]) => ({
      commodity,
      varieties: Array.from(stats.varieties).sort((a, b) => a.localeCompare(b)),
      grades: Array.from(stats.grades).sort((a, b) => a.localeCompare(b)),
      observation_count: stats.count,
    }))
    .sort((a, b) => a.commodity.localeCompare(b.commodity));

  const { rows, unresolvedMarketRowsCount } = joinPricesWithMarkets(
    normalizedPrices,
    safeMarkets
  );

  const dates = Array.from(
    new Set(rows.map((row) => row.arrival_date).filter(Boolean))
  ).sort((a, b) => b.localeCompare(a));

  const districts = Array.from(
    new Set(safeMarkets.map((market) => market.district).filter(Boolean))
  ).sort((a, b) => a.localeCompare(b));

  const latestDate =
    manifest?.date_range?.latest_arrival_date ||
    manifest?.date_range?.max_arrival_date ||
    dates[0] ||
    null;

  const metadata = {
    schema_version: manifest?.schema_version || "1.0.0",
    source_batch_id: manifest?.generated_at
      ? `export_${manifest.generated_at.slice(0, 10).replaceAll("-", "")}`
      : "export_latest",
    price_unit: "per_quintal",
    generated_at_utc: manifest?.generated_at || null,
    min_arrival_date: manifest?.date_range?.min_arrival_date || latestDate,
    max_arrival_date: latestDate,
    distinct_dates_count: dates.length,
    total_price_observations:
      manifest?.counts?.prices_latest ?? normalizedPrices.length,
    total_master_markets: manifest?.counts?.markets ?? safeMarkets.length,
    verified_markets_count: manifest?.counts?.markets ?? safeMarkets.length,
    active_markets_count: activeMarketIds.size,
    total_commodities: safeCommodities.length,
    total_districts: districts.length,
    historical_trends_supported: dates.length >= 2,
  };

  return {
    metadata,
    markets: safeMarkets,
    commodities: safeCommodities,
    rows,
    unresolvedMarketRowsCount,
    dates,
    districts,
  };
}

export async function loadData() {
  // Prefer the real backend exporter format (manifest.json + markets.json + prices_latest.json)
  const manifest = await getJsonOrNull("manifest", { cache: "no-cache" });
  if (manifest && manifest.counts && manifest.date_range) {
    const version =
      manifest?.generated_at || manifest?.date_range?.latest_arrival_date || "";
    const [marketsDoc, pricesDoc] = await Promise.all([
      getJson("markets", undefined, version),
      getJson("prices_latest", undefined, version),
    ]);
    return adaptExportedSnapshot(manifest, marketsDoc, pricesDoc);
  }

  // Fallback to legacy PDF / local sample dataset format
  const metadata = await getJson("metadata", { cache: "no-cache" });
  const version =
    metadata?.source_batch_id || metadata?.max_arrival_date || "";

  const [markets, commodities, prices] = await Promise.all(
    ["markets", "commodities", "prices"].map((name) =>
      getJson(name, undefined, version)
    )
  );

  const safeMarkets = Array.isArray(markets) ? markets : [];
  const safeCommodities = Array.isArray(commodities)
    ? [...commodities].sort((a, b) =>
        String(a.commodity ?? "").localeCompare(String(b.commodity ?? ""))
      )
    : [];

  const { rows, unresolvedMarketRowsCount } = joinPricesWithMarkets(
    prices,
    safeMarkets
  );

  const dates = Array.from(
    new Set(rows.map((row) => row.arrival_date).filter(Boolean))
  ).sort((a, b) => b.localeCompare(a));

  const districts = Array.from(
    new Set(safeMarkets.map((market) => market.district).filter(Boolean))
  ).sort((a, b) => a.localeCompare(b));

  return {
    metadata,
    markets: safeMarkets,
    commodities: safeCommodities,
    rows,
    unresolvedMarketRowsCount,
    dates,
    districts,
  };
}
