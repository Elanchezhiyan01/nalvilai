import { matchesBilingualQuery } from "../i18n/localize.js";

export const UNSPECIFIED_FILTER = "__unspecified__";

/**
 * Filter price rows by optional commodity and arrival date (when date filter is shown).
 */
export function getMatchingCommodityDateRows(rows, commodity, date, showDate = true) {
  if (!Array.isArray(rows) || rows.length === 0) return [];
  const activeCommodity = commodity && commodity !== "all" ? commodity : null;
  const activeDateFilter = showDate && date && date !== "all" ? date : null;
  if (!activeCommodity && !activeDateFilter) return rows;
  return rows.filter((r) => {
    if (activeCommodity && r.commodity !== activeCommodity) return false;
    if (activeDateFilter && r.arrival_date !== activeDateFilter) return false;
    return true;
  });
}

/**
 * Return unique sorted district names that actually have data for the selected crop/date.
 * Falls back to the full markets directory when no rows/scope are active.
 */
export function getScopedDistrictList({
  rows,
  markets,
  commodity,
  date,
  showDate = true,
  sortLabel = (d) => d,
}) {
  const safeRows = Array.isArray(rows) ? rows : [];
  const safeMarkets = Array.isArray(markets) ? markets : [];
  const scopedRows = getMatchingCommodityDateRows(safeRows, commodity, date, showDate);
  const hasCommodityScope = Boolean(commodity && commodity !== "all");
  const hasDateScope = Boolean(showDate && date && date !== "all");
  const source =
    safeRows.length > 0 && (hasCommodityScope || hasDateScope)
      ? scopedRows
      : safeMarkets;

  return Array.from(
    new Set(source.map((item) => item.district).filter(Boolean))
  ).sort((a, b) => sortLabel(a).localeCompare(sortLabel(b)));
}

/**
 * Determine whether any narrowing filter (beyond arrival date) is active.
 */
export function hasNarrowingFilter(filters = {}) {
  const {
    commodity,
    district,
    marketId,
    variety,
    grade,
    search,
  } = filters || {};

  if (commodity && commodity !== "all") return true;
  if (district && district !== "all") return true;
  if (marketId != null && marketId !== "all" && marketId !== "") {
    if (!Array.isArray(marketId) || marketId.length > 0) return true;
  }
  if (variety && variety !== "all") return true;
  if (grade && grade !== "all") return true;
  if (typeof search === "string" && search.trim().length > 0) return true;
  return false;
}

/**
 * Filter joined price rows.
 * - "all" (or empty/undefined) includes all rows, including null values.
 * - "__unspecified__" filters explicitly to null/empty values.
 * - District filtering uses the joined district from markets.json.
 * - Optional search matches Tamil and English names for commodity, market_name, and district.
 */
export function filterPriceRows(
  rows,
  { date, commodity, district, marketId, variety, grade, search } = {}
) {
  const safeRows = Array.isArray(rows) ? rows : [];
  const trimmedSearch = typeof search === "string" ? search.trim() : "";

  return safeRows.filter((row) => {
    if (date && date !== "all" && row.arrival_date !== date) {
      return false;
    }

    if (commodity && commodity !== "all" && row.commodity !== commodity) {
      return false;
    }

    if (district && district !== "all" && row.district !== district) {
      return false;
    }

    if (marketId != null && marketId !== "all" && marketId !== "") {
      if (Array.isArray(marketId)) {
        if (marketId.length > 0) {
          const allowedIds = new Set(marketId.map(Number));
          if (!allowedIds.has(Number(row.market_id))) {
            return false;
          }
        }
      } else if (Number(marketId) !== Number(row.market_id)) {
        return false;
      }
    }

    if (variety && variety !== "all") {
      if (variety === UNSPECIFIED_FILTER) {
        if (row.variety !== null && row.variety !== undefined && row.variety !== "") {
          return false;
        }
      } else if (row.variety !== variety) {
        return false;
      }
    }

    if (grade && grade !== "all") {
      if (grade === UNSPECIFIED_FILTER) {
        if (row.grade !== null && row.grade !== undefined && row.grade !== "") {
          return false;
        }
      } else if (row.grade !== grade) {
        return false;
      }
    }

    if (trimmedSearch.length > 0) {
      const matched =
        matchesBilingualQuery(row.commodity, "commodities", trimmedSearch) ||
        matchesBilingualQuery(row.market_name, "markets", trimmedSearch) ||
        matchesBilingualQuery(row.district, "districts", trimmedSearch);
      if (!matched) {
        return false;
      }
    }

    return true;
  });
}

/**
 * Sort price rows without mutating the input array.
 * Null/undefined values sort to the end regardless of direction.
 */
export function sortPriceRows(
  rows,
  sortKey = "modal_price",
  sortDir = "desc"
) {
  const safeRows = Array.isArray(rows) ? [...rows] : [];
  const dir = sortDir === "asc" ? 1 : -1;

  return safeRows.sort((a, b) => {
    const valA = a?.[sortKey];
    const valB = b?.[sortKey];

    const nullA = valA === null || valA === undefined || valA === "";
    const nullB = valB === null || valB === undefined || valB === "";

    if (nullA && nullB) return 0;
    if (nullA) return 1;
    if (nullB) return -1;

    if (typeof valA === "number" && typeof valB === "number") {
      if (valA !== valB) {
        return (valA - valB) * dir;
      }
    } else {
      const cmp = String(valA).localeCompare(String(valB));
      if (cmp !== 0) {
        return cmp * dir;
      }
    }

    return (Number(a?.price_id) || 0) - (Number(b?.price_id) || 0);
  });
}

/**
 * Rank rows descending by modal_price (never min_price or max_price).
 * Separate variety/grade rows are never merged.
 */
export function rankMarketsByModalPrice(rows) {
  const safeRows = Array.isArray(rows) ? [...rows] : [];

  return safeRows.sort((a, b) => {
    const modalDiff = (Number(b?.modal_price) || 0) - (Number(a?.modal_price) || 0);
    if (modalDiff !== 0) return modalDiff;

    const nameCmp = String(a?.market_name ?? "").localeCompare(
      String(b?.market_name ?? "")
    );
    if (nameCmp !== 0) return nameCmp;

    return (Number(a?.price_id) || 0) - (Number(b?.price_id) || 0);
  });
}

/**
 * Calculate comparison summary (highest modal, lowest modal, spread, highest price IDs).
 */
export function calculateComparisonSummary(rows) {
  const safeRows = Array.isArray(rows)
    ? rows.filter((row) => Number.isFinite(row?.modal_price))
    : [];

  if (safeRows.length === 0) {
    return {
      highestModal: null,
      lowestModal: null,
      priceSpread: null,
      highestPriceIds: [],
    };
  }

  let highestModal = -Infinity;
  let lowestModal = Infinity;

  for (const row of safeRows) {
    if (row.modal_price > highestModal) highestModal = row.modal_price;
    if (row.modal_price < lowestModal) lowestModal = row.modal_price;
  }

  const highestPriceIds = safeRows
    .filter((row) => row.modal_price === highestModal)
    .map((row) => row.price_id);

  return {
    highestModal,
    lowestModal,
    priceSpread: highestModal - lowestModal,
    highestPriceIds,
  };
}

/**
 * Calculate net return for a market observation.
 * - Rejects quantity <= 0, modalPrice <= 0, and negative transportCost or otherExpenses.
 * - Converts kg to quintals using kg / 100.
 * - Negative net returns are valid and flagged with isLoss: true.
 */
export function calculateNetReturn({
  quantity,
  unit = "quintal",
  modalPrice,
  transportCost = 0,
  otherExpenses = 0,
} = {}) {
  const errors = [];

  const parsedQty = typeof quantity === "number" ? quantity : Number(quantity);
  if (
    quantity === "" ||
    quantity === null ||
    quantity === undefined ||
    typeof quantity === "boolean" ||
    !Number.isFinite(parsedQty) ||
    parsedQty <= 0
  ) {
    errors.push("quantity");
  }

  const normalizedUnit = String(unit).toLowerCase();
  const isKg = normalizedUnit === "kg" || normalizedUnit === "kilograms";
  const isQuintal =
    normalizedUnit === "quintal" || normalizedUnit === "quintals";
  if (!isKg && !isQuintal) {
    errors.push("unit");
  }

  const parsedPrice =
    typeof modalPrice === "number" ? modalPrice : Number(modalPrice);
  if (
    modalPrice === "" ||
    modalPrice === null ||
    modalPrice === undefined ||
    typeof modalPrice === "boolean" ||
    !Number.isFinite(parsedPrice) ||
    parsedPrice <= 0
  ) {
    errors.push("modalPrice");
  }

  const parsedTransport =
    transportCost === "" || transportCost === undefined || transportCost === null
      ? 0
      : Number(transportCost);
  if (
    typeof transportCost === "boolean" ||
    !Number.isFinite(parsedTransport) ||
    parsedTransport < 0
  ) {
    errors.push("transportCost");
  }

  const parsedExpenses =
    otherExpenses === "" || otherExpenses === undefined || otherExpenses === null
      ? 0
      : Number(otherExpenses);
  if (
    typeof otherExpenses === "boolean" ||
    !Number.isFinite(parsedExpenses) ||
    parsedExpenses < 0
  ) {
    errors.push("otherExpenses");
  }

  if (errors.length > 0) {
    return {
      valid: false,
      errors,
      quintals: null,
      grossRevenue: null,
      netReturn: null,
      isLoss: false,
    };
  }

  const quintals = isKg ? parsedQty / 100 : parsedQty;
  const grossRevenue = quintals * parsedPrice;
  const netReturn = grossRevenue - parsedTransport - parsedExpenses;

  return {
    valid: true,
    errors: [],
    quintals,
    grossRevenue,
    netReturn,
    isLoss: netReturn < 0,
  };
}

/**
 * Summarize modal prices per district (min, median, average, max, reporting markets count).
 */
export function summarizeByDistrict(rows) {
  const safeRows = Array.isArray(rows) ? rows : [];
  const grouped = new Map();

  for (const row of safeRows) {
    if (!row?.district || !Number.isFinite(row?.modal_price)) continue;
    if (!grouped.has(row.district)) {
      grouped.set(row.district, []);
    }
    grouped.get(row.district).push(row);
  }

  const summaries = [];
  for (const [district, districtRows] of grouped.entries()) {
    const modals = districtRows
      .map((r) => r.modal_price)
      .sort((a, b) => a - b);
    const sum = modals.reduce((acc, v) => acc + v, 0);
    const mid = Math.floor(modals.length / 2);
    const medianModal =
      modals.length % 2 === 1
        ? modals[mid]
        : (modals[mid - 1] + modals[mid]) / 2;

    const reportingMarketsCount = new Set(
      districtRows.map((r) => r.market_id)
    ).size;

    summaries.push({
      district,
      minModal: modals[0],
      medianModal,
      avgModal: sum / modals.length,
      maxModal: modals[modals.length - 1],
      priceSpread: modals[modals.length - 1] - modals[0],
      reportingMarketsCount,
      observationCount: districtRows.length,
    });
  }

  return summaries.sort((a, b) => a.district.localeCompare(b.district));
}

/**
 * Summarize commodity price distribution across markets, varieties, and grades.
 * Never merges separate variety/grade rows.
 */
export function summarizeCommodityDistribution(rows) {
  const safeRows = Array.isArray(rows) ? rows : [];

  return rankMarketsByModalPrice(safeRows).map((row) => ({
    price_id: row.price_id,
    market_id: row.market_id,
    market_name: row.market_name,
    district: row.district,
    commodity: row.commodity,
    variety: row.variety ?? null,
    grade: row.grade ?? null,
    min_price: row.min_price ?? null,
    modal_price: row.modal_price,
    max_price: row.max_price ?? null,
    arrival_date: row.arrival_date,
  }));
}

/**
 * Compute market verification and reporting coverage from master markets and joined rows.
 */
export function getQualityCoverage(markets, rows) {
  const safeMarkets = Array.isArray(markets) ? markets : [];
  const safeRows = Array.isArray(rows) ? rows : [];

  const reportingIds = new Set(safeRows.map((row) => row.market_id));

  const verifiedMarkets = safeMarkets.filter(
    (m) => m.verification_status === "verified"
  );
  const needsReviewMarkets = safeMarkets.filter(
    (m) => m.verification_status === "NEEDS_REVIEW"
  );
  const reportingMarketsList = safeMarkets.filter((m) =>
    reportingIds.has(m.market_id)
  );
  const nonReportingMarkets = safeMarkets.filter(
    (m) => !reportingIds.has(m.market_id)
  );
  const verifiedNonReportingMarkets = verifiedMarkets.filter(
    (m) => !reportingIds.has(m.market_id)
  );
  const missingCoordsMarkets = verifiedMarkets.filter(
    (m) => !Number.isFinite(m.latitude) || !Number.isFinite(m.longitude)
  );

  return {
    total: safeMarkets.length,
    verified: verifiedMarkets.length,
    needsReview: needsReviewMarkets.length,
    reportingMarkets: reportingMarketsList.length,
    nonReportingMarkets,
    verifiedNonReportingMarkets,
    missingCoordsCount: missingCoordsMarkets.length,
  };
}

/**
 * Reconcile selected price IDs after filter changes, falling back to top rows
 * when the commodity changes or no previously selected rows remain valid.
 */
export function reconcileSelectedIds(
  prevIds,
  nextMatchingRows,
  sameCommodity,
  fallbackCount
) {
  const validIds = new Set(nextMatchingRows.map((row) => row.price_id));
  const kept = prevIds.filter((id) => validIds.has(id));
  if (kept.length > 0 && sameCommodity) {
    return kept;
  }
  return nextMatchingRows
    .slice(0, Math.min(fallbackCount, nextMatchingRows.length))
    .map((row) => row.price_id);
}

/**
 * Toggle a price ID within a bounded selection list.
 */
export function toggleSelectionWithLimit(prevIds, priceId, maxLimit) {
  if (prevIds.includes(priceId)) {
    return {
      ids: prevIds.filter((id) => id !== priceId),
      limitExceeded: false,
    };
  }
  if (prevIds.length >= maxLimit) {
    return { ids: prevIds, limitExceeded: true };
  }
  return { ids: [...prevIds, priceId], limitExceeded: false };
}

/**
 * Summarize each crop for a given date (or the latest arrival_date present in rows).
 * Returns best row (highest modal_price), distinct marketCount, and avg modal_price.
 * Sorted by marketCount descending.
 */
export function cropSummaries(rows, date) {
  const safeRows = Array.isArray(rows) ? rows : [];
  if (safeRows.length === 0) return [];

  let targetDate = date && date !== "all" ? date : null;
  if (!targetDate) {
    for (const row of safeRows) {
      if (row?.arrival_date && (!targetDate || row.arrival_date > targetDate)) {
        targetDate = row.arrival_date;
      }
    }
  }

  const grouped = new Map();
  for (const row of safeRows) {
    if (!row?.commodity || !Number.isFinite(row?.modal_price)) continue;
    if (targetDate && row.arrival_date !== targetDate) continue;
    if (!grouped.has(row.commodity)) {
      grouped.set(row.commodity, []);
    }
    grouped.get(row.commodity).push(row);
  }

  const summaries = [];
  for (const [commodity, cropRows] of grouped.entries()) {
    const ranked = rankMarketsByModalPrice(cropRows);
    const bestRow = ranked[0];
    const marketIds = new Set(cropRows.map((r) => r.market_id));
    const sum = cropRows.reduce((acc, r) => acc + r.modal_price, 0);
    summaries.push({
      commodity,
      date: targetDate || bestRow.arrival_date || null,
      bestRow,
      bestModal: bestRow.modal_price,
      marketCount: marketIds.size,
      avgModal: sum / cropRows.length,
      observationCount: cropRows.length,
    });
  }

  return summaries.sort((a, b) => {
    if (b.marketCount !== a.marketCount) return b.marketCount - a.marketCount;
    if (b.bestModal !== a.bestModal) return b.bestModal - a.bestModal;
    return a.commodity.localeCompare(b.commodity);
  });
}
