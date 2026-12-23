import { useMemo, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Badge } from "@tamildesignsystem/react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useData } from "../../context/DataContext.jsx";
import { useSelectedCrop } from "../../context/CropSelectionContext.jsx";
import { Filters } from "../../components/Filters.jsx";
import { MetricsStrip } from "../../components/MetricsStrip.jsx";
import { EmptyState } from "../../components/EmptyState.jsx";
import { PriceValue } from "../../components/PriceValue.jsx";
import {
  AlertTriangleIcon,
  CalculatorIcon,
  CrosshairIcon,
  InfoIcon,
  TrendUpIcon,
} from "../../components/Icons.jsx";
import { InfoTip } from "../../components/InfoTip.jsx";
import {
  COMPARE_INITIAL_COUNT,
  COMPARE_MAX,
  COMPARE_MIN,
} from "../../config/defaults.js";
import { useCompactViewport } from "../../hooks/useMobileViewport.js";
import { getCompactMarketName, getLocalizedName } from "../../i18n/localize.js";
import { distanceKm } from "../../utils/distance.js";
import { formatINR } from "../../utils/format.js";
import {
  calculateComparisonSummary,
  filterPriceRows,
  rankMarketsByModalPrice,
  reconcileSelectedIds,
  toggleSelectionWithLimit,
} from "../../utils/price.js";

function CompareTooltip({ active, payload }) {
  const { i18n } = useTranslation();
  if (!active || !payload || payload.length === 0) return null;
  const item = payload[0]?.payload;
  if (!item) return null;
  return (
    <div className="chart-tooltip">
      <p className="chart-tooltip-title">{item.marketLabel}</p>
      <div className="chart-tooltip-row">
        <span>{item.varietyLabel}</span>
        <strong className="tabular-nums">
          <PriceValue value={item.modal_price} lang={i18n.language === "en" ? "en" : "ta"} />
        </strong>
      </div>
    </div>
  );
}

export function Compare() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const isCompact = useCompactViewport();
  const location = useLocation();
  const navigate = useNavigate();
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

  const [selectedIds, setSelectedIds] = useState(() =>
    initialRows.length > 0
      ? initialRows.slice(0, COMPARE_INITIAL_COUNT).map((r) => r.price_id)
      : null
  );
  const [limitWarning, setLimitWarning] = useState(false);

  const [locationState, setLocationState] = useState("idle");
  const [userCoords, setUserCoords] = useState(null);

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
      filteredRows.slice(0, COMPARE_INITIAL_COUNT).map((r) => r.price_id),
    [selectedIds, filteredRows]
  );

  const selectedRows = useMemo(() => {
    const idSet = new Set(effectiveSelectedIds);
    return filteredRows.filter((row) => idSet.has(row.price_id));
  }, [filteredRows, effectiveSelectedIds]);

  const summary = useMemo(
    () => calculateComparisonSummary(selectedRows),
    [selectedRows]
  );

  const chartData = useMemo(() => {
    return selectedRows.map((row) => {
      const marketLabel = getLocalizedName("markets", row.market_name, lang);
      const varietyLabel = getLocalizedName(
        "varieties",
        row.variety,
        lang,
        t("unspecified")
      );
      return {
        price_id: row.price_id,
        shortName:
          marketLabel.length > 18
            ? `${marketLabel.slice(0, 17)}…`
            : marketLabel,
        marketLabel,
        varietyLabel,
        modal_price: row.modal_price,
        isHighest: summary.highestPriceIds.includes(row.price_id),
      };
    });
  }, [selectedRows, summary.highestPriceIds, lang, t]);

  const metrics = useMemo(
    () => [
      {
        id: "highest",
        label: t(
          isCompact
            ? "farmer.compare.highestModalLabelShort"
            : "farmer.compare.highestModalLabel"
        ),
        value: <PriceValue value={summary.highestModal} lang={lang} />,
        tone: "primary",
      },
      {
        id: "lowest",
        label: t(
          isCompact
            ? "farmer.compare.lowestModalLabelShort"
            : "farmer.compare.lowestModalLabel"
        ),
        value: <PriceValue value={summary.lowestModal} lang={lang} />,
      },
      {
        id: "spread",
        label: t(
          isCompact
            ? "farmer.compare.priceSpreadLabelShort"
            : "farmer.compare.priceSpreadLabel"
        ),
        value: <PriceValue value={summary.priceSpread} lang={lang} />,
      },
    ],
    [summary, t, isCompact, lang]
  );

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
          filteredRows.slice(0, COMPARE_INITIAL_COUNT).map((r) => r.price_id),
        nextMatching,
        nextFilters.commodity === effectiveCommodity,
        COMPARE_INITIAL_COUNT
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

  function toggleRowSelection(priceId) {
    setSelectedIds((prev) => {
      const currentIds =
        prev ??
        filteredRows.slice(0, COMPARE_INITIAL_COUNT).map((r) => r.price_id);
      const next = toggleSelectionWithLimit(currentIds, priceId, COMPARE_MAX);
      setLimitWarning(next.limitExceeded);
      return next.ids;
    });
  }

  function handleUseMyLocation() {
    if (
      typeof navigator === "undefined" ||
      !navigator.geolocation ||
      typeof navigator.geolocation.getCurrentPosition !== "function"
    ) {
      setLocationState("unavailable");
      return;
    }

    setLocationState("loading");
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setUserCoords({
          lat: position.coords.latitude,
          lon: position.coords.longitude,
        });
        setLocationState("ready");
      },
      (err) => {
        if (err && err.code === 1) {
          setLocationState("denied");
        } else {
          setLocationState("unavailable");
        }
      },
      { enableHighAccuracy: false, timeout: 15000, maximumAge: 60000 }
    );
  }

  function renderDistance(row) {
    if (!userCoords) return "—";
    const km = distanceKm(
      userCoords.lat,
      userCoords.lon,
      row.latitude,
      row.longitude
    );
    if (km === null) {
      return `${t("farmer.compare.noCoordinates")} (—)`;
    }
    return t(
      isCompact
        ? "farmer.compare.distanceLabelShort"
        : "farmer.compare.distanceLabel",
      { km: km.toFixed(1) }
    );
  }

  return (
    <div className="page-stack">
      <header className="page-header-row">
        <div className="page-header">
          <h1 className="page-title">{t("farmer.compare.title")}</h1>
          <p className="page-subtitle">{t("farmer.compare.description")}</p>
        </div>

        <div className="actions-row">
          <button
            type="button"
            className="btn btn-outline btn-sm"
            onClick={handleUseMyLocation}
            disabled={locationState === "loading"}
          >
            <CrosshairIcon size={16} />
            <span>
              {locationState === "loading"
                ? t("farmer.compare.locationLoading")
                : t(
                    isCompact
                      ? "farmer.compare.useMyLocationShort"
                      : "farmer.compare.useMyLocation"
                  )}
            </span>
          </button>
          {isCompact ? (
            <InfoTip label={t("farmer.compare.locationSectionTitleShort")}>
              {locationState === "ready"
                ? t("farmer.compare.straightLineNote")
                : t("farmer.compare.districtFallbackHint")}
            </InfoTip>
          ) : null}
        </div>
      </header>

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

      {locationState === "ready" && !isCompact ? (
        <div className="banner banner-info" role="status">
          <InfoIcon size={16} className="banner-icon" />
          <div className="banner-content">
            {t("farmer.compare.straightLineNote")}
          </div>
        </div>
      ) : null}

      {locationState === "denied" ? (
        <div className="banner banner-warning" role="status">
          <AlertTriangleIcon size={16} className="banner-icon" />
          <div className="banner-content">
            {t(
              isCompact
                ? "farmer.compare.locationDeniedShort"
                : "farmer.compare.locationDenied"
            )}
          </div>
        </div>
      ) : null}

      {locationState === "unavailable" ? (
        <div className="banner banner-warning" role="status">
          <AlertTriangleIcon size={16} className="banner-icon" />
          <div className="banner-content">
            {t("farmer.compare.locationUnavailable")}
          </div>
        </div>
      ) : null}

      <div className="workbench-grid workbench-grid--results-first">
        <aside className="card card-compact">
          <div className="section-header" style={{ marginBottom: "12px" }}>
            <div>
              <h2 className="section-title">
                {t(
                  isCompact
                    ? "farmer.compare.selectMarketsToggleShort"
                    : "farmer.compare.selectMarketsToggle",
                  {
                    selected: selectedRows.length,
                    max: COMPARE_MAX,
                  }
                )}
              </h2>
              <p className="section-subtitle">{t("farmer.compare.limitHint")}</p>
            </div>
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
                const fullMarketName = getLocalizedName("markets", row.market_name, lang);
                const marketName = isCompact
                  ? getCompactMarketName(fullMarketName)
                  : fullMarketName;
                const districtName = getLocalizedName("districts", row.district, lang);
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
                      onChange={() => toggleRowSelection(row.price_id)}
                      aria-label={t("farmer.compare.selectRowLabel", {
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
                        {userCoords ? ` · ${renderDistance(row)}` : ""}
                      </span>
                    </span>
                  </label>
                );
              })}
            </div>
          )}
        </aside>

        <div className="page-stack">
          {selectedRows.length < COMPARE_MIN ? (
            <div className="banner banner-info" role="status">
              <InfoIcon size={16} className="banner-icon" />
              <div className="banner-content">
                {t(
                  isCompact
                    ? "farmer.compare.minRequiredShort"
                    : "farmer.compare.minRequired"
                )}
              </div>
            </div>
          ) : (
            <div className="page-stack">
              <MetricsStrip
                items={metrics}
                columns={3}
                ariaLabel={t("farmer.compare.selectedMarketsHeading")}
              />

              <section className="card">
                <figure className="chart-figure">
                  <figcaption className="section-header" style={{ marginBottom: 0 }}>
                    <h2 className="section-title">
                      {t("farmer.compare.chartTitle")}
                    </h2>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={() =>
                        navigate("/calculator", {
                          state: {
                            commodity: filters.commodity,
                            selectedPriceIds: selectedRows.map((r) => r.price_id),
                          },
                        })
                      }
                    >
                      <CalculatorIcon size={16} />
                      <span>
                        {t(
                          isCompact
                            ? "farmer.compare.sendToCalculatorShort"
                            : "farmer.compare.sendToCalculator"
                        )}
                      </span>
                    </button>
                  </figcaption>

                  <div className="chart-box" style={{ height: "240px" }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={chartData}
                        layout="vertical"
                        margin={{ top: 4, right: 24, left: 8, bottom: 4 }}
                      >
                        <CartesianGrid
                          strokeDasharray="3 3"
                          stroke="var(--chart-grid)"
                          horizontal={false}
                        />
                        <XAxis
                          type="number"
                          tick={{
                            fontSize: 12,
                            fill: "var(--text-muted)",
                            fontFamily: "var(--font-mono)",
                          }}
                          axisLine={{ stroke: "var(--chart-axis)" }}
                          tickLine={false}
                          tickFormatter={(v) => formatINR(v)}
                        />
                        <YAxis
                          type="category"
                          dataKey="shortName"
                          width={150}
                          tick={{
                            fontSize: 12,
                            fill: "var(--text-secondary)",
                            fontFamily: "var(--font-active)",
                          }}
                          axisLine={false}
                          tickLine={false}
                        />
                        <Tooltip content={<CompareTooltip />} />
                        <Bar dataKey="modal_price" radius={[0, 4, 4, 0]} barSize={22}>
                          {chartData.map((entry) => (
                            <Cell
                              key={entry.price_id}
                              fill={
                                entry.isHighest
                                  ? "var(--chart-1)"
                                  : "var(--chart-neutral)"
                              }
                            />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </figure>
              </section>

              {selectedRows.map((row) => {
                const isHighest = summary.highestPriceIds.includes(
                  row.price_id
                );
                return (
                  <article
                    key={row.price_id}
                    className={`card card-compact compare-card ${isHighest ? "compare-card--best" : ""}`}
                  >
                    <div className="filter-header" style={{ marginBottom: 0 }}>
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
                      {isHighest ? (
                        <Badge
                          variant="default"
                          className={`rounded-[var(--radius-xs)] ${lang === "ta" ? "font-tamil tamil-label" : ""}`}
                        >
                          <TrendUpIcon size={16} />
                          <span>
                            {t(
                              isCompact
                                ? "farmer.compare.highestBadgeShort"
                                : "farmer.compare.highestBadge"
                            )}
                          </span>
                        </Badge>
                      ) : null}
                    </div>

                    <div className="kv-row">
                      <span className="kv-label">{t("district")}</span>
                      <span className="kv-value">
                        {getLocalizedName("districts", row.district, lang)}
                      </span>
                    </div>
                    <div className="kv-row">
                      <span className="kv-label">{t("variety")}</span>
                      <span className="kv-value">
                        {getLocalizedName(
                          "varieties",
                          row.variety,
                          lang,
                          t("unspecified")
                        )}
                      </span>
                    </div>
                    <div className="kv-row">
                      <span className="kv-label">{t("grade")}</span>
                      <span className="kv-value">
                        {getLocalizedName(
                          "grades",
                          row.grade,
                          lang,
                          t("unspecified")
                        )}
                      </span>
                    </div>
                    <div className="kv-row">
                      <span className="kv-label">{t("modal_price")}</span>
                      <span className="kv-value tabular-nums">
                        <PriceValue value={row.modal_price} lang={lang} />
                      </span>
                    </div>
                    <div className="kv-row">
                      <span className="kv-label">{t("min_price")}</span>
                      <span className="kv-value tabular-nums">
                        <PriceValue value={row.min_price} lang={lang} />
                      </span>
                    </div>
                    <div className="kv-row">
                      <span className="kv-label">{t("max_price")}</span>
                      <span className="kv-value tabular-nums">
                        <PriceValue value={row.max_price} lang={lang} />
                      </span>
                    </div>
                    {userCoords ? (
                      <div className="kv-row">
                        <span className="kv-label">
                          {t(
                            isCompact
                              ? "farmer.compare.distanceColShort"
                              : "farmer.compare.distanceCol"
                          )}
                          {isCompact ? (
                            <>
                              {" "}
                              <InfoTip label={t("farmer.compare.distanceCol")}>
                                {t("farmer.compare.straightLineNote")}
                              </InfoTip>
                            </>
                          ) : null}
                        </span>
                        <span className="kv-value tabular-nums">
                          {renderDistance(row)}
                        </span>
                      </div>
                    ) : null}
                  </article>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
