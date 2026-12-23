import { useId, useMemo, useState } from "react";
import { useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Badge } from "@tamildesignsystem/react";
import { useData } from "../../context/DataContext.jsx";
import { useSelectedCrop } from "../../context/CropSelectionContext.jsx";
import { Filters } from "../../components/Filters.jsx";
import { Disclaimer } from "../../components/Disclaimer.jsx";
import { EmptyState } from "../../components/EmptyState.jsx";
import { PriceValue } from "../../components/PriceValue.jsx";
import {
  AlertTriangleIcon,
  InfoIcon,
  TrendDownIcon,
  TrendUpIcon,
} from "../../components/Icons.jsx";
import { InfoTip } from "../../components/InfoTip.jsx";
import {
  CALCULATOR_INITIAL_COUNT,
  CALCULATOR_MAX_MARKETS,
  DEFAULT_CALCULATOR_VALUES,
} from "../../config/defaults.js";
import { useCompactViewport } from "../../hooks/useMobileViewport.js";
import { getCompactMarketName, getLocalizedName } from "../../i18n/localize.js";
import { formatINR, formatNumber } from "../../utils/format.js";
import {
  calculateNetReturn,
  filterPriceRows,
  rankMarketsByModalPrice,
  reconcileSelectedIds,
  toggleSelectionWithLimit,
} from "../../utils/price.js";

export function Calculator() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const isCompact = useCompactViewport();
  const location = useLocation();
  const baseId = useId();
  const { data } = useData();
  const { selectedCrop, setSelectedCrop } = useSelectedCrop();

  const defaultCommodity =
    location.state?.commodity ||
    selectedCrop ||
    data.commodities[0]?.commodity ||
    "";
  const defaultDate = data.metadata?.max_arrival_date || data.dates[0] || "all";

  const [filters, setFilters] = useState({
    date: defaultDate,
    commodity: defaultCommodity,
    district: "all",
    variety: "all",
    grade: "all",
  });

  const effectiveCommodity = filters.commodity || defaultCommodity;
  const effectiveFilters = useMemo(
    () => ({ ...filters, commodity: effectiveCommodity }),
    [filters, effectiveCommodity]
  );

  const initialRows = useMemo(
    () =>
      effectiveCommodity
        ? rankMarketsByModalPrice(
            filterPriceRows(data.rows, {
              date: defaultDate,
              commodity: effectiveCommodity,
            })
          )
        : [],
    [data.rows, defaultDate, effectiveCommodity]
  );

  const [selectedIds, setSelectedIds] = useState(() => {
    const incoming = Array.isArray(location.state?.selectedPriceIds)
      ? location.state.selectedPriceIds
      : [];
    const validIncoming = incoming.filter((id) =>
      initialRows.some((r) => r.price_id === id)
    );
    if (validIncoming.length > 0) {
      return validIncoming.slice(0, CALCULATOR_MAX_MARKETS);
    }
    return initialRows.length > 0
      ? initialRows.slice(0, CALCULATOR_INITIAL_COUNT).map((r) => r.price_id)
      : null;
  });

  const [quantity, setQuantity] = useState(DEFAULT_CALCULATOR_VALUES.quantity);
  const [unit, setUnit] = useState(DEFAULT_CALCULATOR_VALUES.unit);
  const [otherExpenses, setOtherExpenses] = useState(
    DEFAULT_CALCULATOR_VALUES.otherExpenses
  );
  const [transportCosts, setTransportCosts] = useState({});
  const [limitWarning, setLimitWarning] = useState(false);

  const filteredRows = useMemo(
    () =>
      effectiveCommodity
        ? rankMarketsByModalPrice(filterPriceRows(data.rows, effectiveFilters))
        : [],
    [data.rows, effectiveFilters, effectiveCommodity]
  );

  const effectiveSelectedIds = useMemo(
    () =>
      selectedIds ??
      filteredRows.slice(0, CALCULATOR_INITIAL_COUNT).map((r) => r.price_id),
    [selectedIds, filteredRows]
  );

  const selectedRows = useMemo(() => {
    const idSet = new Set(effectiveSelectedIds);
    return filteredRows.filter((row) => idSet.has(row.price_id));
  }, [filteredRows, effectiveSelectedIds]);

  function handleFilterChange(nextFilters) {
    if (nextFilters.commodity && nextFilters.commodity !== selectedCrop) {
      setSelectedCrop(nextFilters.commodity);
    }
    setFilters(nextFilters);
    setLimitWarning(false);
    const nextMatching = rankMarketsByModalPrice(
      filterPriceRows(data.rows, nextFilters)
    );
    setSelectedIds((prev) =>
      reconcileSelectedIds(
        prev ??
          filteredRows.slice(0, CALCULATOR_INITIAL_COUNT).map((r) => r.price_id),
        nextMatching,
        nextFilters.commodity === effectiveCommodity,
        CALCULATOR_INITIAL_COUNT
      )
    );
  }

  function handleReset() {
    handleFilterChange({
      date: defaultDate,
      commodity: selectedCrop || data.commodities[0]?.commodity || "",
      district: "all",
      variety: "all",
      grade: "all",
    });
  }

  function toggleMarket(priceId) {
    setSelectedIds((prev) => {
      const currentIds =
        prev ??
        filteredRows.slice(0, CALCULATOR_INITIAL_COUNT).map((r) => r.price_id);
      const next = toggleSelectionWithLimit(
        currentIds,
        priceId,
        CALCULATOR_MAX_MARKETS
      );
      setLimitWarning(next.limitExceeded);
      return next.ids;
    });
  }

  const parsedQty = quantity === "" ? NaN : Number(quantity);
  const qtyInvalid =
    quantity === "" || !Number.isFinite(parsedQty) || parsedQty <= 0;

  const parsedExpenses = otherExpenses === "" ? 0 : Number(otherExpenses);
  const expensesInvalid = !Number.isFinite(parsedExpenses) || parsedExpenses < 0;

  const equivalentQuintals =
    !qtyInvalid ? (unit === "kg" ? parsedQty / 100 : parsedQty) : null;

  const computedEntries = useMemo(() => {
    return selectedRows.map((row) => {
      const rawTransport = transportCosts[row.price_id] ?? "0";
      const parsedTransport =
        rawTransport === "" ? 0 : Number(rawTransport);
      const transportInvalid =
        !Number.isFinite(parsedTransport) || parsedTransport < 0;

      const calculation = calculateNetReturn({
        quantity: quantity === "" ? NaN : Number(quantity),
        unit,
        modalPrice: row.modal_price,
        transportCost: rawTransport === "" ? 0 : Number(rawTransport),
        otherExpenses: otherExpenses === "" ? 0 : Number(otherExpenses),
      });

      return {
        row,
        rawTransport,
        transportInvalid,
        parsedTransport,
        calculation,
      };
    });
  }, [selectedRows, transportCosts, quantity, unit, otherExpenses]);

  const bestNetReturn = useMemo(() => {
    const validReturns = computedEntries
      .filter((entry) => entry.calculation.valid)
      .map((entry) => entry.calculation.netReturn);
    return validReturns.length > 0 ? Math.max(...validReturns) : null;
  }, [computedEntries]);

  return (
    <div className="page-stack">
      <header className="page-header">
        <h1 className="page-title">{t("farmer.calculator.title")}</h1>
        <p className="page-subtitle">{t("farmer.calculator.description")}</p>
      </header>

      <Disclaimer />

      <Filters
        dates={data.dates}
        commodities={data.commodities}
        markets={data.markets}
        rows={data.rows}
        values={effectiveFilters}
        onChange={handleFilterChange}
        onReset={handleReset}
        showDate
        showCommodity
        showDistrict
        showMarket={false}
        showVariety
        showGrade
        commodityRequired
        compact
      />

      <div className="workbench-grid workbench-grid--results-first">
        <aside className="page-stack">
          <section className="card card-compact">
            <div className="page-stack" style={{ gap: "16px" }}>
              <div className="field">
                <label className="field-label" htmlFor={`${baseId}-qty`}>
                  {t(
                    isCompact
                      ? "farmer.calculator.quantityLabelShort"
                      : "farmer.calculator.quantityLabel"
                  )}
                </label>
                <input
                  id={`${baseId}-qty`}
                  type="number"
                  inputMode="decimal"
                  min="0.01"
                  step="any"
                  className="input tabular-nums"
                  value={quantity}
                  onChange={(e) => setQuantity(e.target.value)}
                  aria-invalid={qtyInvalid}
                  aria-describedby={
                    qtyInvalid ? `${baseId}-qty-err` : `${baseId}-qty-help`
                  }
                />
                {qtyInvalid ? (
                  <p id={`${baseId}-qty-err`} className="field-error" role="alert">
                    {t("farmer.calculator.quantityError")}
                  </p>
                ) : (
                  <p id={`${baseId}-qty-help`} className="helper-text tabular-nums">
                    {t("farmer.calculator.equivalentQuintals", {
                      quintals: formatNumber(equivalentQuintals, lang, {
                        maximumFractionDigits: 2,
                      }),
                    })}
                  </p>
                )}
              </div>

              <div className="field">
                <label className="field-label field-label-with-tip" htmlFor={`${baseId}-unit`}>
                  <span>{t("farmer.calculator.unitLabel")}</span>
                  {isCompact ? (
                    <InfoTip label={t("farmer.calculator.unitQuintalNote")}>
                      {t("farmer.calculator.unitQuintalNote")}
                    </InfoTip>
                  ) : null}
                </label>
                <select
                  id={`${baseId}-unit`}
                  className="select"
                  value={unit}
                  onChange={(e) => setUnit(e.target.value)}
                >
                  <option value="kg">{t("farmer.calculator.unitKg")}</option>
                  <option value="quintal">
                    {t(
                      isCompact
                        ? "farmer.calculator.unitQuintalShort"
                        : "farmer.calculator.unitQuintal"
                    )}
                  </option>
                </select>
              </div>

              <div className="field">
                <label className="field-label field-label-with-tip" htmlFor={`${baseId}-expenses`}>
                  <span>{t("farmer.calculator.otherExpensesLabel")}</span>
                  {isCompact ? (
                    <InfoTip label={t("farmer.calculator.otherExpensesLabel")}>
                      {t("farmer.calculator.otherExpensesHelp")}
                    </InfoTip>
                  ) : null}
                </label>
                <input
                  id={`${baseId}-expenses`}
                  type="number"
                  inputMode="decimal"
                  min="0"
                  step="any"
                  className="input tabular-nums"
                  value={otherExpenses}
                  onChange={(e) => setOtherExpenses(e.target.value)}
                  aria-invalid={expensesInvalid}
                  aria-describedby={
                    expensesInvalid
                      ? `${baseId}-exp-err`
                      : isCompact
                        ? undefined
                        : `${baseId}-exp-help`
                  }
                />
                {expensesInvalid ? (
                  <p id={`${baseId}-exp-err`} className="field-error" role="alert">
                    {t("farmer.calculator.expensesError")}
                  </p>
                ) : !isCompact ? (
                  <p id={`${baseId}-exp-help`} className="helper-text">
                    {t("farmer.calculator.otherExpensesHelp")}
                  </p>
                ) : null}
              </div>
            </div>
          </section>

          <section className="card card-compact">
            <div className="section-header" style={{ marginBottom: "12px" }}>
              <h2 className="section-title">
                {t(
                  isCompact
                    ? "farmer.calculator.selectMarketsToggleShort"
                    : "farmer.calculator.selectMarketsToggle",
                  {
                    selected: selectedRows.length,
                    max: CALCULATOR_MAX_MARKETS,
                  }
                )}
              </h2>
            </div>

            {limitWarning ? (
              <div
                className="banner banner-warning"
                role="status"
                style={{ marginBottom: "12px" }}
              >
                <AlertTriangleIcon size={16} className="banner-icon" />
                <div className="banner-content">
                  {t(
                    isCompact
                      ? "farmer.compare.maxReachedShort"
                      : "farmer.compare.maxReached"
                  )}
                </div>
              </div>
            ) : null}

            {filteredRows.length === 0 ? (
              <EmptyState
                title={t("status.emptyTitle")}
                description={t("farmer.compare.noMarketsForCrop")}
                actionLabel={t("status.clearFilters")}
                onAction={handleReset}
              />
            ) : (
              <div className="selection-list">
                {filteredRows.map((row) => {
                  const isSelected = effectiveSelectedIds.includes(row.price_id);
                  const fullMarketName = getLocalizedName(
                    "markets",
                    row.market_name,
                    lang
                  );
                  const marketName = isCompact
                    ? getCompactMarketName(fullMarketName)
                    : fullMarketName;
                  const districtName = getLocalizedName(
                    "districts",
                    row.district,
                    lang
                  );
                  const varietyName = getLocalizedName(
                    "varieties",
                    row.variety,
                    lang,
                    t("unspecified")
                  );
                  const gradeName = getLocalizedName(
                    "grades",
                    row.grade,
                    lang,
                    t("unspecified")
                  );

                  return (
                    <label
                      key={row.price_id}
                      className={`selection-option ${isSelected ? "is-selected" : ""}`}
                    >
                      <input
                        type="checkbox"
                        className="selection-checkbox"
                        checked={isSelected}
                        onChange={() => toggleMarket(row.price_id)}
                        aria-label={t("farmer.calculator.selectMarketCheckbox", {
                          market: marketName,
                        })}
                      />
                      <span className="selection-body">
                        <span className="selection-title">
                          {marketName} ({districtName})
                        </span>
                        <span className="selection-meta">
                          {t("variety")}: {varietyName} · {t("grade")}: {gradeName}
                        </span>
                        <span className="selection-meta tabular-nums">
                          <strong>
                            <PriceValue value={row.modal_price} lang={lang} />
                          </strong>
                        </span>
                      </span>
                    </label>
                  );
                })}
              </div>
            )}
          </section>
        </aside>

        <div className="page-stack">
          {selectedRows.length === 0 ? (
            <div className="banner banner-info" role="status">
              <InfoIcon size={16} className="banner-icon" />
              <div className="banner-content">
                {t(
                  isCompact
                    ? "farmer.calculator.selectAtLeastOneShort"
                    : "farmer.calculator.selectAtLeastOne"
                )}
              </div>
            </div>
          ) : (
            <section className="page-stack">
              <h2 className="section-title">
                {t("farmer.calculator.marketsHeading")}
              </h2>

              <div className="page-stack">
                {computedEntries.map(
                  ({
                    row,
                    rawTransport,
                    transportInvalid,
                    parsedTransport,
                    calculation,
                  }) => {
                    const isBest =
                      calculation.valid &&
                      bestNetReturn !== null &&
                      calculation.netReturn === bestNetReturn &&
                      !calculation.isLoss;
                    const transportInputId = `${baseId}-transport-${row.price_id}`;
                    const transportErrorId = `${baseId}-transport-err-${row.price_id}`;

                    return (
                      <article
                        key={row.price_id}
                        className={`card card-compact compare-card ${isBest ? "compare-card--best" : ""}`}
                      >
                        <div className="filter-header" style={{ marginBottom: 0 }}>
                          <div>
                            <h3
                              className="section-title"
                              title={getLocalizedName("markets", row.market_name, lang)}
                            >
                              {isCompact
                                ? getCompactMarketName(
                                    getLocalizedName("markets", row.market_name, lang)
                                  )
                                : getLocalizedName("markets", row.market_name, lang)}
                            </h3>
                            <p className="section-subtitle">
                              {getLocalizedName("districts", row.district, lang)} ·{" "}
                              {getLocalizedName(
                                "varieties",
                                row.variety,
                                lang,
                                t("unspecified")
                              )}{" "}
                              ·{" "}
                              {getLocalizedName(
                                "grades",
                                row.grade,
                                lang,
                                t("unspecified")
                              )}
                            </p>
                          </div>

                          {isBest ? (
                            <Badge
                              variant="default"
                              className={`rounded-[var(--radius-xs)] ${lang === "ta" ? "font-tamil tamil-label" : ""}`}
                            >
                              <TrendUpIcon size={16} />
                              <span>
                                {t(
                                  isCompact
                                    ? "farmer.calculator.bestReturnBadgeShort"
                                    : "farmer.calculator.bestReturnBadge"
                                )}
                              </span>
                            </Badge>
                          ) : null}
                        </div>

                        <div className="field">
                          <label className="field-label" htmlFor={transportInputId}>
                            {t(
                              isCompact
                                ? "farmer.calculator.transportPerMarketShort"
                                : "farmer.calculator.transportPerMarket"
                            )}
                          </label>
                          <input
                            id={transportInputId}
                            type="number"
                            inputMode="decimal"
                            min="0"
                            step="any"
                            className="input tabular-nums"
                            value={rawTransport}
                            onChange={(e) =>
                              setTransportCosts((prev) => ({
                                ...prev,
                                [row.price_id]: e.target.value,
                              }))
                            }
                            aria-invalid={transportInvalid}
                            aria-describedby={
                              transportInvalid ? transportErrorId : undefined
                            }
                          />
                          {transportInvalid ? (
                            <p
                              id={transportErrorId}
                              className="field-error"
                              role="alert"
                            >
                              {t("farmer.calculator.transportError")}
                            </p>
                          ) : null}
                        </div>

                        <div className="kv-row">
                          <span className="kv-label">
                            {t("farmer.calculator.modalPricePerQuintal")}
                          </span>
                          <span className="kv-value tabular-nums">
                            <PriceValue value={row.modal_price} lang={lang} />
                          </span>
                        </div>

                        <div className="kv-row">
                          <span className="kv-label">
                            {t("farmer.calculator.grossRevenue")}
                          </span>
                          <span className="kv-value tabular-nums">
                            {calculation.valid
                              ? formatINR(calculation.grossRevenue)
                              : "—"}
                          </span>
                        </div>

                        <div className="kv-row">
                          <span className="kv-label">
                            {t(
                              isCompact
                                ? "farmer.calculator.totalDeductionsShort"
                                : "farmer.calculator.totalDeductions"
                            )}
                          </span>
                          <span className="kv-value tabular-nums">
                            {!transportInvalid && !expensesInvalid
                              ? formatINR(parsedTransport + parsedExpenses)
                              : "—"}
                          </span>
                        </div>

                        <div
                          className={`calc-net-highlight ${calculation.isLoss ? "calc-net-highlight--loss" : ""}`}
                        >
                          <div>
                            <div className="kv-label">
                              {t(
                                isCompact
                                  ? "farmer.calculator.netReturnShort"
                                  : "farmer.calculator.netReturn"
                              )}
                            </div>
                            <div className="calc-net-amount tabular-nums">
                              {calculation.valid
                                ? formatINR(calculation.netReturn)
                                : "—"}
                            </div>
                          </div>

                          {calculation.valid ? (
                            <Badge
                              variant={calculation.isLoss ? "destructive" : "success"}
                              className={`rounded-[var(--radius-xs)] ${lang === "ta" ? "font-tamil tamil-label" : ""}`}
                            >
                              {calculation.isLoss ? (
                                <TrendDownIcon size={16} />
                              ) : (
                                <TrendUpIcon size={16} />
                              )}
                              <span>
                                {calculation.isLoss
                                  ? t(
                                      isCompact
                                        ? "farmer.calculator.lossBadgeShort"
                                        : "farmer.calculator.lossBadge"
                                    )
                                  : t(
                                      isCompact
                                        ? "farmer.calculator.profitBadgeShort"
                                        : "farmer.calculator.profitBadge"
                                    )}
                              </span>
                            </Badge>
                          ) : null}
                        </div>
                      </article>
                    );
                  }
                )}
              </div>
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
