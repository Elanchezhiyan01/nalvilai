import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@tamildesignsystem/react";
import { ChevronDownIcon, ChevronUpIcon, SearchIcon } from "./Icons.jsx";
import { Pagination } from "./Pagination.jsx";
import { PriceValue } from "./PriceValue.jsx";
import { EmptyState } from "./EmptyState.jsx";
import { useCompactViewport, useMobileViewport } from "../hooks/useMobileViewport.js";
import { getCompactMarketName, getLocalizedName } from "../i18n/localize.js";
import {
  MOBILE_LIST_INITIAL,
  MOBILE_LIST_STEP,
  NARROWING_THRESHOLD,
  PAGE_SIZE_DEFAULT,
} from "../config/defaults.js";
import {
  formatINR,
  formatNumber,
  formatShortDateDisplay,
} from "../utils/format.js";

const FULL_COLUMNS = [
  { key: "commodity", labelKey: "table.commodity", numeric: false },
  { key: "variety", labelKey: "table.variety", numeric: false },
  { key: "grade", labelKey: "table.grade", numeric: false },
  { key: "district", labelKey: "table.district", numeric: false },
  { key: "market_name", labelKey: "table.market", numeric: false },
  { key: "min_price", labelKey: "table.minPrice", numeric: true },
  { key: "max_price", labelKey: "table.maxPrice", numeric: true },
  { key: "modal_price", labelKey: "table.modalPrice", numeric: true },
];

const COMPACT_COLUMNS = [
  { key: "market_name", labelKey: "table.market", numeric: false },
  { key: "district", labelKey: "table.district", numeric: false },
  { key: "variety", labelKey: "table.variety", numeric: false },
  { key: "modal_price", labelKey: "table.modalPrice", numeric: true },
];

const MOBILE_SORT_OPTIONS = [
  { key: "modal_price", labelKey: "table.modalPriceShort", defaultDir: "desc" },
  { key: "min_price", labelKey: "table.minPriceShort", defaultDir: "desc" },
  { key: "max_price", labelKey: "table.maxPriceShort", defaultDir: "desc" },
  { key: "market_name", labelKey: "table.market", defaultDir: "asc" },
  { key: "commodity", labelKey: "table.commodity", defaultDir: "asc" },
];

export function PriceTable({
  rows = [],
  sortKey = "modal_price",
  sortDir = "desc",
  onSort,
  page = 1,
  pageSize = PAGE_SIZE_DEFAULT,
  onPageChange,
  onResetFilters,
  showRank = false,
  highlightBest = false,
  compact = false,
  progressive = false,
  isUnlocked = true,
  totalAvailableCount = 0,
  quickPicks,
  onQuickPick,
  filters,
  initialMobileCount = MOBILE_LIST_INITIAL,
  stepCount = MOBILE_LIST_STEP,
  narrowingThreshold = NARROWING_THRESHOLD,
}) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const isTamil = lang === "ta";
  const isMobile = useMobileViewport();
  const isCompact = useCompactViewport();
  const [visibleCount, setVisibleCount] = useState(initialMobileCount);
  const [expandedMarketIds, setExpandedMarketIds] = useState(() => new Set());

  const filterResetKey = JSON.stringify([
    filters?.date ?? "",
    filters?.commodity ?? "",
    filters?.district ?? "",
    filters?.marketId ?? "",
    filters?.variety ?? "",
    filters?.grade ?? "",
    filters?.search ?? "",
    sortKey,
    sortDir,
    initialMobileCount,
    isMobile,
  ]);

  useEffect(() => {
    setVisibleCount(initialMobileCount);
  }, [filterResetKey, initialMobileCount]);

  const textCellClass = isTamil ? "font-tamil tamil-body" : "";
  const labelClass = isTamil ? "font-tamil tamil-label" : "";

  if (isMobile) {
    if (progressive && !isUnlocked) {
      const quickCommodities = quickPicks?.commodities ?? [];
      const quickDistricts = quickPicks?.districts ?? [];

      return (
        <div className="idle-discovery-card" role="status">
          <div className="idle-discovery-head">
            <span className="idle-discovery-icon" aria-hidden="true">
              <SearchIcon size={18} />
            </span>
            <div>
              <h3 className={`idle-discovery-title ${isTamil ? "font-tamil tamil-heading" : ""}`}>
                {t(isCompact ? "farmer.prices.idleTitleShort" : "farmer.prices.idleTitle")}
              </h3>
              <p className={`idle-discovery-body ${textCellClass}`}>
                {t(isCompact ? "farmer.prices.idleBodyShort" : "farmer.prices.idleBody", {
                  count: formatNumber(totalAvailableCount, lang),
                })}
              </p>
            </div>
          </div>

          {quickCommodities.length > 0 && onQuickPick ? (
            <div className="idle-quick-section">
              <span className={`idle-quick-label ${labelClass}`}>
                {t(
                  isCompact
                    ? "farmer.prices.quickPickCropsShort"
                    : "farmer.prices.quickPickCrops"
                )}
              </span>
              <div className="quick-chips-row">
                {quickCommodities.map((crop) => (
                  <button
                    key={crop}
                    type="button"
                    className={`crop-chip ${labelClass}`}
                    onClick={() => onQuickPick({ commodity: crop })}
                  >
                    {getLocalizedName("commodities", crop, lang)}
                  </button>
                ))}
              </div>
            </div>
          ) : null}

          {quickDistricts.length > 0 && onQuickPick ? (
            <div className="idle-quick-section">
              <span className={`idle-quick-label ${labelClass}`}>
                {t(
                  isCompact
                    ? "farmer.prices.quickPickDistrictsShort"
                    : "farmer.prices.quickPickDistricts"
                )}
              </span>
              <div className="quick-chips-row">
                {quickDistricts.map((dist) => (
                  <button
                    key={dist}
                    type="button"
                    className={`crop-chip ${labelClass}`}
                    onClick={() => onQuickPick({ district: dist })}
                  >
                    {getLocalizedName("districts", dist, lang)}
                  </button>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      );
    }

    if (rows.length === 0) {
      return (
        <EmptyState
          title={t("status.emptyTitle")}
          description={t(
            isCompact ? "status.emptyDescriptionShort" : "status.emptyDescription"
          )}
          actionLabel={onResetFilters ? t("status.clearFilters") : undefined}
          onAction={onResetFilters}
          onQuickPick={onQuickPick}
        />
      );
    }

    const mobileRows = rows.slice(0, visibleCount);
    const remaining = Math.max(0, rows.length - mobileRows.length);
    const nextBatch = Math.min(stepCount, remaining);
    const isMixedCrop =
      filters && (!filters.commodity || filters.commodity === "all");

    const missingFacets = [];
    if (!filters?.district || filters.district === "all") {
      missingFacets.push(t("filters.district"));
    }
    if (!filters?.variety || filters.variety === "all") {
      missingFacets.push(t("filters.variety"));
    }

    const showNarrowHint =
      rows.length > narrowingThreshold &&
      remaining > 0 &&
      missingFacets.length > 0;

    function toggleExpandedMarket(priceId) {
      setExpandedMarketIds((prev) => {
        const next = new Set(prev);
        if (next.has(priceId)) {
          next.delete(priceId);
        } else {
          next.add(priceId);
        }
        return next;
      });
    }

    return (
      <div className="mobile-price-results">
        {onSort ? (
          <div className="mobile-sort-bar">
            <label
              htmlFor="mobile-price-sort"
              className={`mobile-sort-label ${labelClass}`}
            >
              {t("table.mobileSortLabel")}
            </label>
            <select
              id="mobile-price-sort"
              className="mobile-sort-select"
              value={sortKey}
              onChange={(e) => {
                const nextKey = e.target.value;
                if (nextKey !== sortKey) {
                  onSort(nextKey);
                }
              }}
            >
              {MOBILE_SORT_OPTIONS.map((opt) => (
                <option key={opt.key} value={opt.key}>
                  {t(opt.labelKey)}
                </option>
              ))}
            </select>
            <button
              type="button"
              className={`sort-dir-btn ${labelClass}`}
              onClick={() => onSort(sortKey)}
              aria-label={t("table.sortBy", {
                column: t(
                  MOBILE_SORT_OPTIONS.find((o) => o.key === sortKey)?.labelKey ||
                    "table.modalPriceShort"
                ),
              })}
            >
              {sortDir === "desc" ? t("table.sortDescShort") : t("table.sortAscShort")}
            </button>
          </div>
        ) : null}

        <div className="mobile-list-unit-header">
          <span className={`mobile-list-unit-label ${labelClass}`}>
            {t("table.perQuintalHeader")}
          </span>
        </div>

        {isMixedCrop ? (
          <p className={`mobile-context-note ${textCellClass}`}>
            {t(
              isCompact
                ? "farmer.prices.mixedCropNoteShort"
                : "farmer.prices.mixedCropNote"
            )}
          </p>
        ) : null}

        {showNarrowHint ? (
          <p className={`narrow-hint ${textCellClass}`}>
            {t(isCompact ? "farmer.prices.narrowHintShort" : "farmer.prices.narrowHint", {
              shown: formatNumber(mobileRows.length, lang),
              total: formatNumber(rows.length, lang),
              facets: missingFacets.join(" / "),
            })}
          </p>
        ) : null}

        <div className="price-card-list">
          {mobileRows.map((row, idx) => {
            const rankNumber = idx + 1;
            const isBestRow =
              (highlightBest || (sortKey === "modal_price" && sortDir === "desc")) &&
              rankNumber === 1;
            const hasMinMax = row.min_price != null || row.max_price != null;
            const rangeText = hasMinMax
              ? `${formatINR(row.min_price)} – ${formatINR(row.max_price)}`
              : "—";
            const fullMarketName = getLocalizedName("markets", row.market_name, lang);
            const compactMarketName = getCompactMarketName(fullMarketName);
            const hasShortening = compactMarketName !== fullMarketName;
            const isExpanded = expandedMarketIds.has(row.price_id);
            const displayedMarket =
              isCompact && hasShortening && !isExpanded
                ? compactMarketName
                : fullMarketName;

            return (
              <article
                key={row.price_id}
                className={`price-row-card ${isBestRow ? "is-best" : ""}`}
              >
                <div className="price-row-top">
                  <div className="price-row-identity">
                    <span
                      className={`rank-chip ${isBestRow ? "rank-chip--best" : ""}`}
                    >
                      {rankNumber}
                    </span>
                    <div className="price-row-market-block">
                      {isCompact && hasShortening ? (
                        <button
                          type="button"
                          className={`price-row-market price-row-market-btn ${isExpanded ? "is-expanded" : ""} ${textCellClass}`}
                          title={fullMarketName}
                          aria-expanded={isExpanded}
                          onClick={() => toggleExpandedMarket(row.price_id)}
                        >
                          {displayedMarket}
                        </button>
                      ) : (
                        <div
                          className={`price-row-market ${textCellClass}`}
                          title={fullMarketName}
                        >
                          {displayedMarket}
                        </div>
                      )}
                      <div className={`price-row-district ${labelClass}`}>
                        {getLocalizedName("districts", row.district, lang)}
                      </div>
                    </div>
                  </div>
                  <div className="price-row-modal-block">
                    <div className="price-row-modal tabular-nums">
                      <PriceValue value={row.modal_price} lang={lang} />
                    </div>
                    {lang === "en" && Number.isFinite(row.modal_price) ? (
                      <div className="price-row-kg tabular-nums">
                        {t("cropTile.perKg", {
                          price: formatINR(
                            Number((row.modal_price / 100).toFixed(2))
                          ).replace(/^₹/, ""),
                        })}
                      </div>
                    ) : null}
                  </div>
                </div>

                <div className="price-row-bottom">
                  <div className={`price-row-tags ${textCellClass}`}>
                    <span className="crop-pill">
                      {getLocalizedName("commodities", row.commodity, lang)}
                    </span>
                    <span>
                      {getLocalizedName(
                        "varieties",
                        row.variety,
                        lang,
                        t("unspecified")
                      )}
                    </span>
                    <span aria-hidden="true">·</span>
                    <span>
                      {getLocalizedName(
                        "grades",
                        row.grade,
                        lang,
                        t("unspecified")
                      )}
                    </span>
                  </div>
                  <span className="price-row-range tabular-nums">
                    {t("table.rangeShort")}: {rangeText}
                  </span>
                </div>
                {row.arrival_date ? (
                  <div className={`price-row-date ${labelClass}`}>
                    {t("farmer.dashboard.priceDateLabel", {
                      date: formatShortDateDisplay(row.arrival_date, lang),
                    })}
                  </div>
                ) : null}
              </article>
            );
          })}
        </div>

        <div className="show-more-bar">
          <span className={`pagination-info tabular-nums ${labelClass}`}>
            {t(isCompact ? "table.showingRangeShort" : "table.showingRange", {
              start: 1,
              end: mobileRows.length,
              total: rows.length,
            })}
          </span>

          {remaining > 0 ? (
            <button
              type="button"
              className={`btn btn-outline btn-sm ${labelClass}`}
              onClick={() => setVisibleCount((prev) => prev + stepCount)}
            >
              {t(
                isCompact ? "farmer.prices.showMoreShort" : "farmer.prices.showMore",
                {
                  count: formatNumber(nextBatch, lang),
                }
              )}
            </button>
          ) : null}
        </div>
      </div>
    );
  }

  const columns = compact ? COMPACT_COLUMNS : FULL_COLUMNS;

  if (rows.length === 0) {
    return (
      <EmptyState
        title={t("status.emptyTitle")}
        description={t("status.emptyDescription")}
        actionLabel={onResetFilters ? t("status.clearFilters") : undefined}
        onAction={onResetFilters}
        onQuickPick={onQuickPick}
      />
    );
  }

  const totalPages = Math.max(1, Math.ceil(rows.length / pageSize));
  const safePage = Math.min(Math.max(1, page), totalPages);
  const offset = (safePage - 1) * pageSize;
  const pagedRows = rows.slice(offset, offset + pageSize);

  function renderSortIcon(key) {
    if (sortKey !== key) return null;
    return sortDir === "asc" ? (
      <ChevronUpIcon size={16} />
    ) : (
      <ChevronDownIcon size={16} />
    );
  }

  return (
    <div>
      <div className="table-scroll">
        <Table className="data-table">
          <TableHeader>
            <TableRow>
              {showRank && (
                <TableHead scope="col" className="num-col col-nowrap">
                  <span className={labelClass}>{t("table.rank")}</span>
                </TableHead>
              )}
              {columns.map((col) => {
                const isSorted = sortKey === col.key;
                const ariaSort = isSorted
                  ? sortDir === "asc"
                    ? "ascending"
                    : "descending"
                  : "none";

                return (
                  <TableHead
                    key={col.key}
                    scope="col"
                    className={col.numeric ? "num-col" : undefined}
                    aria-sort={onSort ? ariaSort : undefined}
                  >
                    {onSort ? (
                      <button
                        type="button"
                        className={`sort-btn ${col.numeric ? "sort-btn--right" : ""}`}
                        onClick={() => onSort(col.key)}
                        aria-label={t("table.sortBy", {
                          column: t(col.labelKey),
                        })}
                      >
                        <span className={labelClass}>{t(col.labelKey)}</span>
                        {renderSortIcon(col.key)}
                      </button>
                    ) : (
                      <span className={labelClass}>{t(col.labelKey)}</span>
                    )}
                  </TableHead>
                );
              })}
            </TableRow>
          </TableHeader>

          <TableBody>
            {pagedRows.map((row, idx) => {
              const rankNumber = offset + idx + 1;
              const isBestRow = highlightBest && rankNumber === 1;

              return (
                <TableRow
                  key={row.price_id}
                  className={isBestRow ? "row-best" : undefined}
                >
                  {showRank && (
                    <TableCell className="num-col col-nowrap">
                      <span
                        className={`rank-chip ${isBestRow ? "rank-chip--best" : ""}`}
                      >
                        {rankNumber}
                      </span>
                    </TableCell>
                  )}
                  {!compact ? (
                    <TableCell className={`col-nowrap ${textCellClass}`}>
                      {getLocalizedName("commodities", row.commodity, lang)}
                    </TableCell>
                  ) : null}
                  {compact ? (
                    <>
                      <TableCell className={textCellClass}>
                        {getLocalizedName("markets", row.market_name, lang)}
                      </TableCell>
                      <TableCell className={`col-nowrap ${textCellClass}`}>
                        {getLocalizedName("districts", row.district, lang)}
                      </TableCell>
                      <TableCell className={textCellClass}>
                        {getLocalizedName(
                          "varieties",
                          row.variety,
                          lang,
                          t("unspecified")
                        )}
                      </TableCell>
                    </>
                  ) : (
                    <>
                      <TableCell className={textCellClass}>
                        {getLocalizedName(
                          "varieties",
                          row.variety,
                          lang,
                          t("unspecified")
                        )}
                      </TableCell>
                      <TableCell className={`col-nowrap ${textCellClass}`}>
                        {getLocalizedName(
                          "grades",
                          row.grade,
                          lang,
                          t("unspecified")
                        )}
                      </TableCell>
                      <TableCell className={`col-nowrap ${textCellClass}`}>
                        {getLocalizedName("districts", row.district, lang)}
                      </TableCell>
                      <TableCell className={textCellClass}>
                        {getLocalizedName("markets", row.market_name, lang)}
                      </TableCell>
                      <TableCell className="num-col tabular-nums">
                        {formatINR(row.min_price)}
                      </TableCell>
                      <TableCell className="num-col tabular-nums">
                        {formatINR(row.max_price)}
                      </TableCell>
                    </>
                  )}
                  <TableCell className="num-col tabular-nums">
                    <strong>
                      <PriceValue value={row.modal_price} lang={lang} />
                    </strong>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>

      {onPageChange && (
        <Pagination
          page={safePage}
          totalPages={totalPages}
          totalItems={rows.length}
          pageSize={pageSize}
          onPageChange={onPageChange}
        />
      )}
    </div>
  );
}
