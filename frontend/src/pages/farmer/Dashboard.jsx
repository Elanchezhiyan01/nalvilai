import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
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
import { PriceTable } from "../../components/PriceTable.jsx";
import { EmptyState } from "../../components/EmptyState.jsx";
import { HeroPriceSection } from "../../components/HeroPriceSection.jsx";
import { PriceValue } from "../../components/PriceValue.jsx";
import {
  CalculatorIcon,
  CompareIcon,
  TableIcon,
} from "../../components/Icons.jsx";
import {
  CALCULATOR_INITIAL_COUNT,
  PAGE_SIZE_DASHBOARD,
  QUICK_PICK_CHIPS_LIMIT,
  TODAYS_BEST_LIMIT,
  TOP_CHART_LIMIT,
} from "../../config/defaults.js";
import { useCompactViewport } from "../../hooks/useMobileViewport.js";
import { getCompactMarketName, getLocalizedName } from "../../i18n/localize.js";
import {
  formatINR,
  formatNumber,
  formatShortDateDisplay,
} from "../../utils/format.js";
import {
  calculateComparisonSummary,
  cropSummaries,
  filterPriceRows,
  rankMarketsByModalPrice,
} from "../../utils/price.js";

function DashboardChartTooltip({ active, payload }) {
  const { i18n } = useTranslation();
  if (!active || !payload || payload.length === 0) return null;
  const item = payload[0]?.payload;
  if (!item) return null;

  return (
    <div className="chart-tooltip">
      <p className="chart-tooltip-title">{item.fullLabel}</p>
      <div className="chart-tooltip-row">
        <span>{item.districtLabel}</span>
        <strong className="tabular-nums">
          <PriceValue value={item.modal_price} lang={i18n.language === "en" ? "en" : "ta"} />
        </strong>
      </div>
    </div>
  );
}

export function Dashboard() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const isCompact = useCompactViewport();
  const { data } = useData();
  const { selectedCrop, setSelectedCrop } = useSelectedCrop();

  const defaultDate = data.metadata?.max_arrival_date || data.dates[0] || "all";

  const [filters, setFilters] = useState({
    date: defaultDate,
    commodity: selectedCrop,
    district: "all",
  });
  const [page, setPage] = useState(1);

  const effectiveFilters = useMemo(
    () => ({ ...filters, commodity: selectedCrop }),
    [filters, selectedCrop]
  );

  const activeDate =
    effectiveFilters.date !== "all" ? effectiveFilters.date : defaultDate;
  const shortDate = formatShortDateDisplay(activeDate, lang);

  const todaysBest = useMemo(() => {
    return cropSummaries(data.rows, activeDate)
      .sort((a, b) => b.bestModal - a.bestModal)
      .slice(0, TODAYS_BEST_LIMIT);
  }, [data.rows, activeDate]);

  const filteredRows = useMemo(
    () => filterPriceRows(data.rows, effectiveFilters),
    [data.rows, effectiveFilters]
  );

  const rankedRows = useMemo(
    () => rankMarketsByModalPrice(filteredRows),
    [filteredRows]
  );

  const summary = useMemo(
    () => calculateComparisonSummary(rankedRows),
    [rankedRows]
  );

  const highestRow = rankedRows[0] || null;
  const lowestRow = rankedRows[rankedRows.length - 1] || null;
  const localizedCrop = getLocalizedName(
    "commodities",
    selectedCrop,
    lang
  );

  const chartData = useMemo(() => {
    return rankedRows.slice(0, TOP_CHART_LIMIT).map((row) => {
      const market = getLocalizedName("markets", row.market_name, lang);
      const compactMarket = getCompactMarketName(market);
      const variety = getLocalizedName(
        "varieties",
        row.variety,
        lang,
        t("unspecified")
      );
      const district = getLocalizedName("districts", row.district, lang);
      const desktopLabel =
        compactMarket.length > 26 ? `${compactMarket.slice(0, 25)}…` : compactMarket;
      return {
        price_id: row.price_id,
        label: `${desktopLabel} (${variety})`,
        compactLabel: `${compactMarket} (${variety})`,
        fullLabel: `${market} · ${variety}`,
        districtLabel: district,
        modal_price: row.modal_price,
        isTop: row.modal_price === summary.highestModal,
      };
    });
  }, [rankedRows, summary.highestModal, lang, t]);

  function formatRowSubtitle(row) {
    if (!row) return "";
    const market = getCompactMarketName(
      getLocalizedName("markets", row.market_name, lang)
    );
    const district = getLocalizedName("districts", row.district, lang);
    const variety = getLocalizedName(
      "varieties",
      row.variety,
      lang,
      t("unspecified")
    );
    const datePart = row.arrival_date
      ? ` · ${t("farmer.dashboard.priceDateLabel", {
          date: formatShortDateDisplay(row.arrival_date, lang),
        })}`
      : "";
    return `${market} (${district}) · ${variety}${datePart}`;
  }

  function handleFilterChange(nextFilters) {
    if (nextFilters.commodity && nextFilters.commodity !== selectedCrop) {
      setSelectedCrop(nextFilters.commodity);
    }
    setFilters(nextFilters);
    setPage(1);
  }

  function handleSelectCrop(commodity) {
    setSelectedCrop(commodity);
    setFilters((prev) => ({ ...prev, commodity }));
    setPage(1);
  }

  function handleReset() {
    setFilters({
      date: defaultDate,
      commodity: selectedCrop,
      district: "all",
    });
    setPage(1);
  }

  const metrics = [
    {
      id: "highest",
      label: t(
        isCompact
          ? "farmer.dashboard.highestModalTitleShort"
          : "farmer.dashboard.highestModalTitle"
      ),
      value: <PriceValue value={summary.highestModal} lang={lang} />,
      subtitle: formatRowSubtitle(highestRow),
      tone: "primary",
    },
    {
      id: "lowest",
      label: t(
        isCompact
          ? "farmer.dashboard.lowestModalTitleShort"
          : "farmer.dashboard.lowestModalTitle"
      ),
      value: <PriceValue value={summary.lowestModal} lang={lang} />,
      subtitle: formatRowSubtitle(lowestRow),
    },
    {
      id: "spread",
      label: t(
        isCompact
          ? "farmer.dashboard.priceSpreadTitleShort"
          : "farmer.dashboard.priceSpreadTitle"
      ),
      value: <PriceValue value={summary.priceSpread} lang={lang} />,
      subtitle: t("farmer.dashboard.observationsCount", {
        count: formatNumber(rankedRows.length, lang),
      }),
    },
  ];

  const quickCropChips = useMemo(() => {
    const top = [...data.commodities]
      .sort(
        (a, b) =>
          Number(b.observation_count ?? 0) - Number(a.observation_count ?? 0)
      )
      .slice(0, QUICK_PICK_CHIPS_LIMIT);

    if (
      selectedCrop &&
      !top.some((item) => item.commodity === selectedCrop)
    ) {
      const selected = data.commodities.find(
        (item) => item.commodity === selectedCrop
      );
      if (selected) {
        return [selected, ...top.slice(0, QUICK_PICK_CHIPS_LIMIT - 1)];
      }
    }
    return top;
  }, [data.commodities, selectedCrop]);

  return (
    <div className="page-stack">
      <HeroPriceSection
        selectedCrop={selectedCrop}
        onSelectCrop={handleSelectCrop}
      />

      <div className="actions-row hero-quick-actions">
        <Link
          to="/compare"
          state={{ commodity: selectedCrop }}
          className="btn btn-outline btn-sm"
        >
          <CompareIcon size={16} />
          <span>
            {t(
              isCompact
                ? "farmer.dashboard.compareSelectedShort"
                : "farmer.dashboard.compareSelected"
            )}
          </span>
        </Link>
        <Link
          to="/calculator"
          state={{
            commodity: selectedCrop,
            selectedPriceIds: rankedRows
              .slice(0, CALCULATOR_INITIAL_COUNT)
              .map((r) => r.price_id),
          }}
          className="btn btn-outline btn-sm"
        >
          <CalculatorIcon size={16} />
          <span>
            {t(
              isCompact
                ? "farmer.dashboard.openCalculatorShort"
                : "farmer.dashboard.openCalculator"
            )}
          </span>
        </Link>
      </div>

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
        showVariety={false}
        showGrade={false}
        commodityRequired
        compact
      />

      <div className="page-stack">
        <MetricsStrip
          items={metrics}
          columns={3}
          ariaLabel={t("farmer.dashboard.topMarketsTitle", {
            crop: localizedCrop,
          })}
        />

        {chartData.length > 0 ? (
          <section className="card card-compact">
            <figure className="chart-figure">
              <figcaption className="section-header" style={{ marginBottom: 0 }}>
                <div className="section-title-block">
                  <h2 className="section-title">
                    {t("farmer.dashboard.chartTitle")}
                  </h2>
                  <p className="chart-caption">
                    {isCompact
                      ? t("farmer.dashboard.topMarketsSubtitleShort")
                      : t("farmer.dashboard.chartSubtitle")}
                  </p>
                </div>
              </figcaption>

              {isCompact ? (
                <ol className="ranked-list dashboard-css-bars">
                  {chartData.map((entry) => {
                    const maxPrice = summary.highestModal || 1;
                    const pct = Math.max(
                      6,
                      Math.round((entry.modal_price / maxPrice) * 100)
                    );
                    return (
                      <li
                        key={entry.price_id}
                        className={`ranked-item${entry.isTop ? " is-best" : ""}`}
                      >
                        <div className="ranked-item-head">
                          <span className="ranked-item-label">
                            {entry.compactLabel}
                          </span>
                          <span className="ranked-item-value tabular-nums">
                            <PriceValue value={entry.modal_price} lang={lang} />
                          </span>
                        </div>
                        <div className="ranked-bar-track" aria-hidden="true">
                          <div
                            className={`ranked-bar-fill${entry.isTop ? " is-best" : ""}`}
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </li>
                    );
                  })}
                </ol>
              ) : (
                <div
                  className="chart-box"
                  style={{ height: Math.max(220, chartData.length * 36 + 44) }}
                >
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={chartData}
                      layout="vertical"
                      margin={{ top: 4, right: 24, left: 4, bottom: 4 }}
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
                        dataKey="label"
                        width={220}
                        tick={{
                          fontSize: 12,
                          fill: "var(--text-secondary)",
                          fontFamily: "var(--font-active)",
                        }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <Tooltip content={<DashboardChartTooltip />} />
                      <Bar
                        dataKey="modal_price"
                        radius={[0, 4, 4, 0]}
                        barSize={22}
                      >
                        {chartData.map((entry) => (
                          <Cell
                            key={entry.price_id}
                            fill={
                              entry.isTop
                                ? "var(--chart-1)"
                                : "var(--chart-neutral)"
                            }
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </figure>
          </section>
        ) : null}

        <section className="card card-compact">
          <div className="section-header">
            <div className="section-title-block">
              <div className="section-title-row">
                <h2 className="section-title">
                  {t(
                    isCompact
                      ? "farmer.dashboard.topMarketsTitleShort"
                      : "farmer.dashboard.topMarketsTitle",
                    {
                      crop: localizedCrop,
                    }
                  )}
                </h2>
                <span className="badge-count">
                  {t("farmer.dashboard.observationsCount", {
                    count: formatNumber(rankedRows.length, lang),
                  })}
                </span>
              </div>
              <p className="section-subtitle">
                {t(
                  isCompact
                    ? "farmer.dashboard.topMarketsSubtitleShort"
                    : "farmer.dashboard.topMarketsSubtitle"
                )}
              </p>
            </div>

            <Link to="/prices" className="link-action">
              <TableIcon size={16} />
              <span>
                {t(
                  isCompact
                    ? "farmer.dashboard.viewAllPricesShort"
                    : "farmer.dashboard.viewAllPrices"
                )}
              </span>
            </Link>
          </div>

          {rankedRows.length === 0 ? (
            <EmptyState
              title={t("status.emptyTitle")}
              description={t("status.emptyDescription")}
              actionLabel={t("status.clearFilters")}
              onAction={handleReset}
            />
          ) : (
            <PriceTable
              rows={rankedRows}
              showRank
              highlightBest
              page={page}
              pageSize={PAGE_SIZE_DASHBOARD}
              onPageChange={setPage}
              onResetFilters={handleReset}
              filters={effectiveFilters}
              initialMobileCount={PAGE_SIZE_DASHBOARD}
            />
          )}
        </section>
      </div>
    </div>
  );
}
