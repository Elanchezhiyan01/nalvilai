import { getCompactMarketName, getLocalizedName } from "../i18n/localize.js";
import { rankMarketsByModalPrice } from "./price.js";

const CHIP_COLORS = [
  "#7c3aed",
  "#e6b422",
  "#16a34a",
  "#dc2626",
  "#0284c7",
  "#d97706",
  "#0d9488",
  "#4f46e5",
];

export function formatKgRate(modalPrice) {
  if (modalPrice === null || modalPrice === undefined || typeof modalPrice === "boolean") {
    return "—";
  }
  const num = Number(modalPrice);
  if (!Number.isFinite(num)) {
    return "—";
  }
  const perKg = Math.round((num / 100) * 10) / 10;
  return Number.isInteger(perKg) ? String(perKg) : perKg.toFixed(1);
}

function getLatestDateForRows(rows) {
  let maxDate = "";
  for (const row of rows) {
    if (row?.arrival_date && row.arrival_date > maxDate) {
      maxDate = row.arrival_date;
    }
  }
  return maxDate;
}

export function buildHeroData(rows, commodities, selectedCrop, lang = "ta") {
  const safeRows = Array.isArray(rows) ? rows : [];
  const safeCommodities = Array.isArray(commodities) ? commodities : [];

  const rankedCommodities = [...safeCommodities].sort(
    (a, b) => Number(b.observation_count ?? 0) - Number(a.observation_count ?? 0)
  );

  const candidates = [];
  if (selectedCrop) {
    candidates.push(selectedCrop);
  }
  for (const item of rankedCommodities) {
    if (item?.commodity && item.commodity !== selectedCrop) {
      candidates.push(item.commodity);
    }
  }

  let activeCrop = selectedCrop || "";
  let cropRows = [];
  for (const candidate of candidates) {
    const matching = safeRows.filter((r) => r.commodity === candidate);
    if (matching.length > 0) {
      activeCrop = candidate;
      cropRows = matching;
      break;
    }
  }

  const latestDate = getLatestDateForRows(cropRows);
  const onLatestDate = latestDate
    ? cropRows.filter((r) => r.arrival_date === latestDate)
    : [];
  const rankedOnLatest = rankMarketsByModalPrice(onLatestDate);
  const bestRow = rankedOnLatest[0] ?? null;

  const cropNameTa = getLocalizedName("commodities", activeCrop, "ta");
  const cropNameEn = getLocalizedName("commodities", activeCrop, "en");
  const bestMarketFull = bestRow
    ? getLocalizedName("markets", bestRow.market_name, lang, "—")
    : "—";
  const bestMarketShort = bestRow
    ? getCompactMarketName(bestMarketFull)
    : "—";

  const pricePerQuintal =
    bestRow && Number.isFinite(Number(bestRow.modal_price))
      ? Number(bestRow.modal_price)
      : null;
  const pricePerKg =
    pricePerQuintal !== null
      ? Math.round((pricePerQuintal / 100) * 10) / 10
      : null;
  const pricePerKgText = formatKgRate(pricePerQuintal);

  const otherCrops = [];
  let colorIndex = 0;
  for (const item of rankedCommodities) {
    const name = item?.commodity;
    if (!name || name === activeCrop) continue;
    const itemRows = safeRows.filter((r) => r.commodity === name);
    if (itemRows.length === 0) continue;
    const itemLatest = getLatestDateForRows(itemRows);
    const itemBest = rankMarketsByModalPrice(
      itemRows.filter((r) => r.arrival_date === itemLatest)
    )[0];
    const modal =
      itemBest && Number.isFinite(Number(itemBest.modal_price))
        ? Number(itemBest.modal_price)
        : null;
    otherCrops.push({
      commodity: name,
      cropNameTa: getLocalizedName("commodities", name, "ta"),
      cropNameEn: getLocalizedName("commodities", name, "en"),
      pricePerQuintal: modal,
      pricePerKgText: formatKgRate(modal),
      color: CHIP_COLORS[colorIndex % CHIP_COLORS.length],
    });
    colorIndex += 1;
    if (otherCrops.length >= 7) break;
  }

  return {
    cropKey: activeCrop,
    cropNameTa,
    cropNameEn,
    latestDate,
    bestMarket: bestRow,
    bestMarketFull,
    bestMarketShort,
    pricePerQuintal,
    pricePerKg,
    pricePerKgText,
    marketRows: rankedOnLatest,
    otherCrops,
  };
}
