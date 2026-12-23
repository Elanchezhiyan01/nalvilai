import { useId, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { RotateCcw, X } from "lucide-react";
import { ClockIcon, FilterIcon, SearchIcon } from "./Icons.jsx";
import { useCompactViewport } from "../hooks/useMobileViewport.js";
import { getLocalizedName, matchesBilingualQuery } from "../i18n/localize.js";
import { formatDateDisplay, formatShortDateDisplay } from "../utils/format.js";
import {
  UNSPECIFIED_FILTER,
  getMatchingCommodityDateRows,
  getScopedDistrictList as buildScopedDistrictList,
} from "../utils/price.js";

export function Filters({
  dates = [],
  commodities = [],
  markets = [],
  rows = [],
  values = {},
  onChange,
  onReset,
  showDate = true,
  showCommodity = true,
  showDistrict = true,
  showMarket = false,
  showVariety = true,
  showGrade = true,
  commodityRequired = false,
  compact = false,
  rowSearchMode = false,
  inlineInSheet = false,
}) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const isCompact = useCompactViewport();
  const baseId = useId();
  const [sheetOpen, setSheetOpen] = useState(false);
  const [cropSearch, setCropSearch] = useState("");
  const activeSearch = rowSearchMode ? values.search ?? "" : cropSearch;

  const sortedCommodities = useMemo(() => {
    return [...commodities].sort((a, b) =>
      String(a.commodity ?? "").localeCompare(String(b.commodity ?? ""))
    );
  }, [commodities]);

  const filteredCommodities = useMemo(() => {
    const matched = sortedCommodities.filter((item) =>
      matchesBilingualQuery(item.commodity, "commodities", activeSearch)
    );
    if (
      values.commodity &&
      values.commodity !== "all" &&
      !matched.some((item) => item.commodity === values.commodity)
    ) {
      const current = sortedCommodities.find(
        (item) => item.commodity === values.commodity
      );
      if (current) {
        return [current, ...matched];
      }
    }
    return matched;
  }, [sortedCommodities, activeSearch, values.commodity]);

  function getScopedDistrictList(commodity, date) {
    return buildScopedDistrictList({
      rows,
      markets,
      commodity,
      date,
      showDate,
      sortLabel: (d) => getLocalizedName("districts", d, lang),
    });
  }

  const districts = useMemo(
    () => getScopedDistrictList(values.commodity, values.date),
    [rows, markets, values.commodity, values.date, showDate, lang]
  );

  const availableMarkets = useMemo(() => {
    const scopedRows = getMatchingCommodityDateRows(
      rows,
      values.commodity,
      values.date,
      showDate
    );
    const activeMarketIds =
      rows.length > 0 && values.commodity && values.commodity !== "all"
        ? new Set(scopedRows.map((r) => Number(r.market_id)))
        : null;

    const list = markets.filter((m) => {
      if (values.district && values.district !== "all" && m.district !== values.district) {
        return false;
      }
      if (activeMarketIds && !activeMarketIds.has(Number(m.market_id))) {
        return false;
      }
      return true;
    });

    return [...list].sort((a, b) =>
      getLocalizedName("markets", a.market_name, lang).localeCompare(
        getLocalizedName("markets", b.market_name, lang)
      )
    );
  }, [rows, markets, values.commodity, values.date, values.district, showDate, lang]);

  const { varieties, hasNullVariety, grades, hasNullGrade } = useMemo(() => {
    if (commodityRequired && !values.commodity) {
      return {
        varieties: [],
        hasNullVariety: false,
        grades: [],
        hasNullGrade: false,
      };
    }

    const relevantRows = rows.filter((r) => {
      if (
        values.commodity &&
        values.commodity !== "all" &&
        r.commodity !== values.commodity
      ) {
        return false;
      }
      if (
        values.district &&
        values.district !== "all" &&
        r.district !== values.district
      ) {
        return false;
      }
      return true;
    });

    if (relevantRows.length > 0) {
      const varietySet = new Set();
      const gradeSet = new Set();
      let nullVariety = false;
      let nullGrade = false;

      for (const row of relevantRows) {
        if (row.variety == null || row.variety === "") {
          nullVariety = true;
        } else {
          varietySet.add(row.variety);
        }
        if (row.grade == null || row.grade === "") {
          nullGrade = true;
        } else {
          gradeSet.add(row.grade);
        }
      }

      return {
        varieties: Array.from(varietySet).sort((a, b) => a.localeCompare(b)),
        hasNullVariety: nullVariety,
        grades: Array.from(gradeSet).sort((a, b) => a.localeCompare(b)),
        hasNullGrade: nullGrade,
      };
    }

    const catalogMatch = commodities.find(
      (c) => c.commodity === values.commodity
    );
    return {
      varieties: [...(catalogMatch?.varieties ?? [])].sort(),
      hasNullVariety: false,
      grades: [...(catalogMatch?.grades ?? [])].sort(),
      hasNullGrade: false,
    };
  }, [rows, commodities, values.commodity, values.district]);

  function updateField(patch) {
    onChange({ ...values, ...patch });
  }

  function handleDistrictChange(nextDistrict) {
    if (
      values.marketId &&
      values.marketId !== "all" &&
      nextDistrict !== "all"
    ) {
      const marketStillValid = markets.some(
        (m) =>
          Number(m.market_id) === Number(values.marketId) &&
          m.district === nextDistrict
      );
      if (!marketStillValid) {
        updateField({ district: nextDistrict, marketId: "all" });
        return;
      }
    }
    updateField({ district: nextDistrict });
  }

  function handleCommodityChange(nextCommodity) {
    const validDistricts = getScopedDistrictList(nextCommodity, values.date);
    const keepDistrict =
      !values.district ||
      values.district === "all" ||
      validDistricts.includes(values.district);

    updateField({
      commodity: nextCommodity,
      ...(keepDistrict ? {} : { district: "all", marketId: "all" }),
      variety: "all",
      grade: "all",
    });
  }

  function handleDateChange(nextDate) {
    const validDistricts = getScopedDistrictList(values.commodity, nextDate);
    const keepDistrict =
      !values.district ||
      values.district === "all" ||
      validDistricts.includes(values.district);

    updateField({
      date: nextDate,
      ...(keepDistrict ? {} : { district: "all", marketId: "all" }),
    });
  }

  function handleResetClick() {
    setCropSearch("");
    if (onReset) {
      onReset();
    }
  }

  function handleSearchChange(nextSearch) {
    if (rowSearchMode) {
      updateField({ search: nextSearch });
    } else {
      setCropSearch(nextSearch);
    }
  }

  const singleDate = dates.length <= 1;
  const activeDate = values.date || dates[0] || "";
  const defaultDate = dates[0] || "";

  const appliedChips = useMemo(() => {
    const chips = [];
    if (showDistrict && values.district && values.district !== "all") {
      chips.push({
        key: "district",
        label: getLocalizedName("districts", values.district, lang),
        onRemove: () => updateField({ district: "all", marketId: "all" }),
      });
    }
    if (showMarket && values.marketId && values.marketId !== "all") {
      const m = markets.find((x) => Number(x.market_id) === Number(values.marketId));
      chips.push({
        key: "marketId",
        label: getLocalizedName("markets", m?.market_name ?? values.marketId, lang),
        onRemove: () => updateField({ marketId: "all" }),
      });
    }
    if (showVariety && values.variety && values.variety !== "all") {
      chips.push({
        key: "variety",
        label:
          values.variety === UNSPECIFIED_FILTER
            ? t("unspecified")
            : getLocalizedName("varieties", values.variety, lang),
        onRemove: () => updateField({ variety: "all" }),
      });
    }
    if (showGrade && values.grade && values.grade !== "all") {
      chips.push({
        key: "grade",
        label:
          values.grade === UNSPECIFIED_FILTER
            ? t("unspecified")
            : getLocalizedName("grades", values.grade, lang),
        onRemove: () => updateField({ grade: "all" }),
      });
    }
    if (showDate && !singleDate && values.date && values.date !== defaultDate) {
      chips.push({
        key: "date",
        label: formatShortDateDisplay(values.date, lang),
        onRemove: () => updateField({ date: defaultDate }),
      });
    }
    return chips;
  }, [
    showDistrict,
    showMarket,
    showVariety,
    showGrade,
    showDate,
    singleDate,
    values.district,
    values.marketId,
    values.variety,
    values.grade,
    values.date,
    defaultDate,
    markets,
    lang,
    t,
  ]);

  const filterControls = (
      <div className={`filter-bar ${compact ? "filter-bar--compact" : ""}`}>
        {showCommodity ? (
          <>
            {rowSearchMode ? (
              <div className="field field--search">
                <label className="field-label" htmlFor={`${baseId}-crop-search`}>
                  {isCompact
                    ? t("filters.rowSearchLabelShort")
                    : t("filters.rowSearchLabel")}
                </label>
                <div className="input-icon-wrap">
                  <input
                    id={`${baseId}-crop-search`}
                    type="search"
                    className="input"
                    value={activeSearch}
                    placeholder={
                      isCompact
                        ? t("filters.rowSearchPlaceholderShort")
                        : t("filters.rowSearchPlaceholder")
                    }
                    onChange={(e) => handleSearchChange(e.target.value)}
                  />
                  <span className="input-icon-left" aria-hidden="true">
                    <SearchIcon size={16} />
                  </span>
                </div>
              </div>
            ) : null}

            <div className="field">
              <label className="field-label" htmlFor={`${baseId}-commodity`}>
                {t("filters.commodity")}
              </label>
              <select
                id={`${baseId}-commodity`}
                className="select"
                value={values.commodity ?? (commodityRequired ? "" : "all")}
                onChange={(e) => handleCommodityChange(e.target.value)}
                required={commodityRequired}
              >
                {!commodityRequired ? (
                  <option value="all">{t("filters.allCrops")}</option>
                ) : null}
                {commodityRequired && !values.commodity ? (
                  <option value="">
                    {isCompact
                      ? t("filters.selectCropShort")
                      : t("filters.selectCrop")}
                  </option>
                ) : null}
                {filteredCommodities.map((item) => (
                  <option key={item.commodity} value={item.commodity}>
                    {getLocalizedName("commodities", item.commodity, lang)}
                  </option>
                ))}
              </select>
            </div>
          </>
        ) : null}

        {showDistrict ? (
          <div className="field">
            <label className="field-label" htmlFor={`${baseId}-district`}>
              {t("filters.district")}
            </label>
            <select
              id={`${baseId}-district`}
              className="select"
              value={values.district ?? "all"}
              onChange={(e) => handleDistrictChange(e.target.value)}
            >
              <option value="all">
                {isCompact
                  ? t("filters.allDistrictsShort")
                  : t("filters.allDistricts")}
              </option>
              {districts.map((d) => (
                <option key={d} value={d}>
                  {getLocalizedName("districts", d, lang)}
                </option>
              ))}
            </select>
          </div>
        ) : null}

        {showMarket ? (
          <div className="field">
            <label className="field-label" htmlFor={`${baseId}-market`}>
              {t("filters.market")}
            </label>
            <select
              id={`${baseId}-market`}
              className="select"
              value={values.marketId ?? "all"}
              onChange={(e) => updateField({ marketId: e.target.value })}
            >
              <option value="all">{t("filters.allMarkets")}</option>
              {availableMarkets.map((m) => (
                <option key={m.market_id} value={String(m.market_id)}>
                  {getLocalizedName("markets", m.market_name, lang)}
                </option>
              ))}
            </select>
          </div>
        ) : null}

        {showVariety ? (
          <div className="field">
            <label className="field-label" htmlFor={`${baseId}-variety`}>
              {t("filters.variety")}
            </label>
            <select
              id={`${baseId}-variety`}
              className="select"
              value={values.variety ?? "all"}
              onChange={(e) => updateField({ variety: e.target.value })}
            >
              <option value="all">
                {isCompact
                  ? t("filters.allVarietiesShort")
                  : t("filters.allVarieties")}
              </option>
              {varieties.map((v) => (
                <option key={v} value={v}>
                  {getLocalizedName("varieties", v, lang)}
                </option>
              ))}
              {hasNullVariety ? (
                <option value={UNSPECIFIED_FILTER}>
                  {t("filters.unspecified")}
                </option>
              ) : null}
            </select>
          </div>
        ) : null}

        {showGrade ? (
          <div className="field">
            <label className="field-label" htmlFor={`${baseId}-grade`}>
              {t("filters.grade")}
            </label>
            <select
              id={`${baseId}-grade`}
              className="select"
              value={values.grade ?? "all"}
              onChange={(e) => updateField({ grade: e.target.value })}
            >
              <option value="all">
                {isCompact ? t("filters.allGradesShort") : t("filters.allGrades")}
              </option>
              {grades.map((g) => (
                <option key={g} value={g}>
                  {getLocalizedName("grades", g, lang)}
                </option>
              ))}
              {hasNullGrade ? (
                <option value={UNSPECIFIED_FILTER}>
                  {t("filters.unspecified")}
                </option>
              ) : null}
            </select>
          </div>
        ) : null}

        {showDate && (!singleDate || compact) ? (
          <div className="field">
            <label className="field-label" htmlFor={`${baseId}-date`}>
              {isCompact ? t("filters.dateShort") : t("filters.date")}
            </label>
            {singleDate ? (
              <div
                id={`${baseId}-date`}
                className="date-readonly-badge"
                title={
                  isCompact
                    ? t("filters.singleDateHintShort")
                    : t("filters.singleDateHint")
                }
              >
                <ClockIcon size={16} />
                <span className="mono-meta">
                  {formatDateDisplay(activeDate, lang)}
                </span>
              </div>
            ) : (
              <select
                id={`${baseId}-date`}
                className="select"
                value={activeDate}
                onChange={(e) => handleDateChange(e.target.value)}
              >
                {dates.map((d) => (
                  <option key={d} value={d}>
                    {formatDateDisplay(d, lang)} ({d})
                  </option>
                ))}
              </select>
            )}
          </div>
        ) : null}

        {compact && onReset && !isCompact ? (
          <div className="field field--reset">
            <button
              type="button"
              className="btn btn-outline btn-sm"
              onClick={handleResetClick}
            >
              <RotateCcw size={14} aria-hidden="true" />
              <span>{t("filters.resetShort")}</span>
            </button>
          </div>
        ) : null}
      </div>
  );

  if (isCompact && !inlineInSheet) {
    return (
      <div className="mobile-filter-trigger-wrap">
        <div className="mobile-filter-trigger-row">
          <button
            type="button"
            className="btn btn-outline prices-filter-btn"
            onClick={() => setSheetOpen(true)}
            aria-expanded={sheetOpen}
          >
            <FilterIcon size={16} />
            <span>{t("filters.headingShort")}</span>
            {appliedChips.length > 0 ? (
              <span className="filter-count-badge tabular-nums">
                {appliedChips.length}
              </span>
            ) : null}
          </button>
          {showCommodity && values.commodity && values.commodity !== "all" ? (
            <span className="mobile-filter-active-crop">
              {getLocalizedName("commodities", values.commodity, lang)}
            </span>
          ) : null}
        </div>

        {appliedChips.length > 0 ? (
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
          </div>
        ) : null}

        {sheetOpen ? (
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
              <div className="filter-sheet-body">{filterControls}</div>
              <div className="filter-sheet-footer">
                {onReset ? (
                  <button
                    type="button"
                    className="btn btn-outline filter-sheet-action"
                    onClick={handleResetClick}
                  >
                    <RotateCcw size={15} aria-hidden="true" />
                    <span>{t("filters.resetShort")}</span>
                  </button>
                ) : (
                  <span />
                )}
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
        ) : null}
      </div>
    );
  }

  return (
    <section
      className={`filter-panel ${compact ? "filter-panel--compact" : ""}`}
      aria-label={t("filters.heading")}
    >
      {!compact && !inlineInSheet ? (
        <div className="filter-header">
          <h2 className="filter-title">
            <FilterIcon size={16} />
            <span>{isCompact ? t("filters.headingShort") : t("filters.heading")}</span>
          </h2>

          <div className="filter-header-actions">
            {showDate && singleDate ? (
              <span
                className="date-pill"
                title={
                  isCompact
                    ? t("filters.singleDateHintShort")
                    : t("filters.singleDateHint")
                }
              >
                <ClockIcon size={16} />
                <span className="mono-meta">
                  {formatDateDisplay(activeDate, lang)}
                </span>
              </span>
            ) : null}

            {onReset ? (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={handleResetClick}
              >
                <RotateCcw size={14} aria-hidden="true" />
                <span>{isCompact ? t("filters.resetShort") : t("filters.reset")}</span>
              </button>
            ) : null}
          </div>
        </div>
      ) : null}

      {filterControls}
    </section>
  );
}
