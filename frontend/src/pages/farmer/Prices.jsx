import { useMemo, useState } from "react";
import { useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { ChevronLeft, RotateCcw, Search, SlidersHorizontal, X } from "lucide-react";
import { useData } from "../../context/DataContext.jsx";
import { useSelectedCrop } from "../../context/CropSelectionContext.jsx";
import { Filters } from "../../components/Filters.jsx";
import { PriceTable } from "../../components/PriceTable.jsx";
import CropTile from "../../components/CropTile.jsx";
import {
  MOBILE_LIST_INITIAL,
  MOBILE_LIST_STEP,
  PAGE_SIZE_DEFAULT,
} from "../../config/defaults.js";
import { useCompactViewport } from "../../hooks/useMobileViewport.js";
import { getLocalizedName, matchesBilingualQuery } from "../../i18n/localize.js";
import { formatNumber, formatShortDateDisplay } from "../../utils/format.js";
import {
  UNSPECIFIED_FILTER,
  cropSummaries,
  filterPriceRows,
  sortPriceRows,
} from "../../utils/price.js";

export function Prices() {
  const { t, i18n } = useTranslation();
  const location = useLocation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const { data } = useData();
  const { setSelectedCrop } = useSelectedCrop();
  const isCompact = useCompactViewport();

  const defaultDate = data.metadata?.max_arrival_date || data.dates[0] || "all";

  const [filters, setFilters] = useState({
    date: defaultDate,
    commodity: location.state?.commodity || "all",
    district: "all",
    marketId: "all",
    variety: "all",
    grade: "all",
    search: "",
  });
  const [sortKey, setSortKey] = useState("modal_price");
  const [sortDir, setSortDir] = useState("desc");
  const [page, setPage] = useState(1);
  const [sheetOpen, setSheetOpen] = useState(false);

  const activeDate = filters.date !== "all" ? filters.date : defaultDate;
  const shortDate = formatShortDateDisplay(activeDate, lang);
  const hasCropSelected = Boolean(filters.commodity && filters.commodity !== "all");
  const hasSearch = Boolean(filters.search && filters.search.trim().length > 0);

  const gridBaseRows = useMemo(() => {
    return filterPriceRows(data.rows, {
      date: activeDate,
      district: filters.district,
      marketId: filters.marketId,
    });
  }, [data.rows, activeDate, filters.district, filters.marketId]);

  const allCropSummaries = useMemo(
    () => cropSummaries(gridBaseRows, activeDate),
    [gridBaseRows, activeDate]
  );

  const visibleCropSummaries = useMemo(() => {
    if (!hasSearch) return allCropSummaries;
    return allCropSummaries.filter((item) =>
      matchesBilingualQuery(item.commodity, "commodities", filters.search)
    );
  }, [allCropSummaries, hasSearch, filters.search]);

  const showCropGrid =
    !hasCropSelected && (!hasSearch || visibleCropSummaries.length > 0);

  const filteredRows = useMemo(
    () => filterPriceRows(data.rows, filters),
    [data.rows, filters]
  );

  const sortedRows = useMemo(
    () => (showCropGrid ? [] : sortPriceRows(filteredRows, sortKey, sortDir)),
    [filteredRows, sortKey, sortDir, showCropGrid]
  );

  const appliedChips = useMemo(() => {
    const chips = [];
    if (filters.commodity && filters.commodity !== "all") {
      chips.push({
        key: "commodity",
        label: getLocalizedName("commodities", filters.commodity, lang),
        onRemove: () =>
          handleFilterChange({
            ...filters,
            commodity: "all",
            variety: "all",
            grade: "all",
          }),
      });
    }
    if (filters.district && filters.district !== "all") {
      chips.push({
        key: "district",
        label: getLocalizedName("districts", filters.district, lang),
        onRemove: () =>
          handleFilterChange({ ...filters, district: "all", marketId: "all" }),
      });
    }
    if (filters.marketId && filters.marketId !== "all") {
      const market = data.markets.find(
        (m) => Number(m.market_id) === Number(filters.marketId)
      );
      chips.push({
        key: "marketId",
        label: getLocalizedName(
          "markets",
          market?.market_name ?? filters.marketId,
          lang
        ),
        onRemove: () => handleFilterChange({ ...filters, marketId: "all" }),
      });
    }
    if (filters.variety && filters.variety !== "all") {
      chips.push({
        key: "variety",
        label:
          filters.variety === UNSPECIFIED_FILTER
            ? t("unspecified")
            : getLocalizedName("varieties", filters.variety, lang),
        onRemove: () => handleFilterChange({ ...filters, variety: "all" }),
      });
    }
    if (filters.grade && filters.grade !== "all") {
      chips.push({
        key: "grade",
        label:
          filters.grade === UNSPECIFIED_FILTER
            ? t("unspecified")
            : getLocalizedName("grades", filters.grade, lang),
        onRemove: () => handleFilterChange({ ...filters, grade: "all" }),
      });
    }
    if (hasSearch) {
      chips.push({
        key: "search",
        label: `“${filters.search.trim()}”`,
        onRemove: () => handleFilterChange({ ...filters, search: "" }),
      });
    }
    if (filters.date && filters.date !== defaultDate) {
      chips.push({
        key: "date",
        label: formatShortDateDisplay(filters.date, lang),
        onRemove: () => handleFilterChange({ ...filters, date: defaultDate }),
      });
    }
    return chips;
  }, [filters, data.markets, defaultDate, hasSearch, lang, t]);

  function handleFilterChange(nextFilters) {
    if (nextFilters.commodity && nextFilters.commodity !== "all") {
      setSelectedCrop(nextFilters.commodity);
    }
    setFilters(nextFilters);
    setPage(1);
  }

  function handleSelectCrop(commodity) {
    setSelectedCrop(commodity);
    setFilters((prev) => ({
      ...prev,
      commodity,
      variety: "all",
      grade: "all",
      search: "",
    }));
    setSortKey("modal_price");
    setSortDir("desc");
    setPage(1);
  }

  function handleReset() {
    setFilters({
      date: defaultDate,
      commodity: "all",
      district: "all",
      marketId: "all",
      variety: "all",
      grade: "all",
      search: "",
    });
    setSortKey("modal_price");
    setSortDir("desc");
    setPage(1);
  }

  function handleSort(columnKey) {
    if (sortKey === columnKey) {
      setSortDir((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(columnKey);
      setSortDir(
        columnKey === "modal_price" ||
          columnKey === "min_price" ||
          columnKey === "max_price"
          ? "desc"
          : "asc"
      );
    }
    setPage(1);
  }

  return (
    <div className="page-stack">
      <header className="page-header">
        <h1 className="page-title">{t("farmer.prices.title")}</h1>
        <p className="page-subtitle">
          {isCompact || lang === "ta"
            ? t("farmer.prices.descriptionShort", { date: shortDate })
            : t("farmer.prices.description")}
        </p>
      </header>

      <div className="prices-toolbar">
        <div className="input-icon-wrap prices-search-wrap">
          <Search size={18} className="input-icon-left" aria-hidden="true" />
          <input
            type="search"
            className="input prices-search-input"
            value={filters.search}
            onChange={(e) =>
              handleFilterChange({ ...filters, search: e.target.value })
            }
            placeholder={t(
              isCompact
                ? "filters.rowSearchPlaceholderShort"
                : "filters.rowSearchPlaceholder"
            )}
            aria-label={t("filters.rowSearchLabel")}
          />
        </div>
        <button
          type="button"
          className="btn btn-outline prices-filter-btn"
          onClick={() => setSheetOpen(true)}
          aria-expanded={sheetOpen}
        >
          <SlidersHorizontal size={18} aria-hidden="true" />
          <span>{t("farmer.prices.filterButton")}</span>
          {appliedChips.length > 0 && (
            <span className="filter-count-badge tabular-nums">
              {appliedChips.length}
            </span>
          )}
        </button>
      </div>

      {appliedChips.length > 0 && (
        <div className="applied-chips-row" role="list">
          {appliedChips.map((chip) => (
            <button
              key={chip.key}
              type="button"
              role="listitem"
              className="applied-chip"
              onClick={chip.onRemove}
              aria-label={t("farmer.prices.removeFilter", { label: chip.label })}
            >
              <span>{chip.label}</span>
              <X size={14} aria-hidden="true" />
            </button>
          ))}
          <button
            type="button"
            className="applied-chip-clear"
            onClick={handleReset}
          >
            <RotateCcw size={13} aria-hidden="true" />
            <span>{t("filters.resetShort")}</span>
          </button>
        </div>
      )}

      {showCropGrid ? (
        <section className="page-stack">
          <div
            className="district-chips-row"
            role="group"
            aria-label={t("filters.district")}
          >
            <button
              type="button"
              className={`crop-chip${filters.district === "all" ? " is-active" : ""}`}
              aria-pressed={filters.district === "all"}
              onClick={() =>
                handleFilterChange({
                  ...filters,
                  district: "all",
                  marketId: "all",
                })
              }
            >
              {t("farmer.prices.allDistrictsChip")}
            </button>
            {data.districts.map((district) => {
              const active = filters.district === district;
              return (
                <button
                  key={district}
                  type="button"
                  className={`crop-chip${active ? " is-active" : ""}`}
                  aria-pressed={active}
                  onClick={() =>
                    handleFilterChange({
                      ...filters,
                      district,
                      marketId: "all",
                    })
                  }
                >
                  {getLocalizedName("districts", district, lang)}
                </button>
              );
            })}
          </div>

          <div className="section-header" style={{ marginBottom: 0 }}>
            <div className="section-title-block">
              <h2 className="section-title">
                {t("farmer.prices.cropGridTitle")}
              </h2>
              <p className="section-subtitle">
                {t("farmer.prices.cropGridSubtitle", { date: shortDate })}
              </p>
            </div>
            <span className="badge-count tabular-nums">
              {formatNumber(visibleCropSummaries.length, lang)}
            </span>
          </div>

          {visibleCropSummaries.length === 0 ? (
            <section className="card">
              <PriceTable
                rows={[]}
                isUnlocked
                onResetFilters={handleReset}
                onQuickPick={(patch) => handleSelectCrop(patch.commodity)}
                filters={filters}
              />
            </section>
          ) : (
            <div className="crop-grid">
              {visibleCropSummaries.map((item) => (
                <CropTile
                  key={item.commodity}
                  summary={item}
                  selected={filters.commodity === item.commodity}
                  onSelect={handleSelectCrop}
                />
              ))}
            </div>
          )}
        </section>
      ) : (
        <section className="card">
          <div className="section-header">
            <div className="section-title-block">
              {hasCropSelected && (
                <button
                  type="button"
                  className="back-to-crops-btn"
                  onClick={() =>
                    handleFilterChange({
                      ...filters,
                      commodity: "all",
                      variety: "all",
                      grade: "all",
                    })
                  }
                >
                  <ChevronLeft size={16} aria-hidden="true" />
                  <span>{t("farmer.prices.backToCrops")}</span>
                </button>
              )}
              <h2 className="section-title tabular-nums">
                {t("farmer.prices.totalRows", {
                  count: formatNumber(sortedRows.length, lang),
                })}
              </h2>
            </div>
          </div>

          <PriceTable
            rows={sortedRows}
            sortKey={sortKey}
            sortDir={sortDir}
            onSort={handleSort}
            page={page}
            pageSize={PAGE_SIZE_DEFAULT}
            onPageChange={setPage}
            onResetFilters={handleReset}
            progressive
            isUnlocked
            totalAvailableCount={filteredRows.length}
            onQuickPick={(patch) => {
              if (patch.commodity) {
                handleSelectCrop(patch.commodity);
              } else {
                handleFilterChange({ ...filters, ...patch });
              }
            }}
            filters={filters}
            initialMobileCount={MOBILE_LIST_INITIAL}
            stepCount={MOBILE_LIST_STEP}
          />
        </section>
      )}

      {sheetOpen && (
        <div
          className="filter-sheet-backdrop"
          role="presentation"
          onClick={() => setSheetOpen(false)}
        >
          <div
            className="filter-sheet"
            role="dialog"
            aria-modal="true"
            aria-label={t("filters.heading")}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="filter-sheet-handle" aria-hidden="true" />
            <div className="filter-sheet-header">
              <h2 className="section-title">{t("filters.heading")}</h2>
              <button
                type="button"
                className="icon-btn filter-sheet-close"
                onClick={() => setSheetOpen(false)}
                aria-label={t("app.closeMenu")}
              >
                <X size={20} aria-hidden="true" />
              </button>
            </div>
            <div className="filter-sheet-body">
              <Filters
                dates={data.dates}
                commodities={data.commodities}
                markets={data.markets}
                rows={data.rows}
                values={filters}
                onChange={handleFilterChange}
                onReset={handleReset}
                showDate
                showCommodity
                showDistrict
                showMarket
                showVariety
                showGrade
                commodityRequired={false}
                rowSearchMode
                inlineInSheet
              />
            </div>
            <div className="filter-sheet-footer">
              <button
                type="button"
                className="btn btn-outline filter-sheet-action"
                onClick={handleReset}
              >
                <RotateCcw size={15} aria-hidden="true" />
                <span>{t("filters.resetShort")}</span>
              </button>
              <button
                type="button"
                className="btn btn-primary filter-sheet-action"
                onClick={() => setSheetOpen(false)}
              >
                {t("farmer.prices.applyFilters")}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
