/**
 * Join daily price observations to market directory records by market_id.
 * Unresolved market references are skipped safely and counted without crashing.
 */
export function joinPricesWithMarkets(prices, markets) {
  const safePrices = Array.isArray(prices) ? prices : [];
  const safeMarkets = Array.isArray(markets) ? markets : [];

  const marketsById = new Map(
    safeMarkets
      .filter((market) => market && market.market_id != null)
      .map((market) => [market.market_id, market])
  );

  const rows = [];
  let unresolvedMarketRowsCount = 0;

  for (const price of safePrices) {
    if (!price || price.market_id == null) {
      unresolvedMarketRowsCount += 1;
      continue;
    }

    const market = marketsById.get(price.market_id);
    if (!market) {
      unresolvedMarketRowsCount += 1;
      continue;
    }

    rows.push({
      ...market,
      ...price,
    });
  }

  return { rows, unresolvedMarketRowsCount };
}
