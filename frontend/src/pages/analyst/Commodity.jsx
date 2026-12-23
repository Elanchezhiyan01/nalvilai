import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useData } from "../../context/DataContext.jsx";
import { useSelectedCrop } from "../../context/CropSelectionContext.jsx";
import { Filters } from "../../components/Filters.jsx";
import { PriceTable } from "../../components/PriceTable.jsx";
import { EmptyState } from "../../components/EmptyState.jsx";
import { ChartTooltip } from "../../components/ChartTooltip.jsx";
import {
  CHART_AXIS_TICK_STYLE,
  MOBILE_DISTRIBUTION_LIMIT,
  MOBILE_LIST_INITIAL,
  MOBILE_LIST_STEP,
  PAGE_SIZE_DEFAULT,
} from "../../config/defaults.js";
import { useCompactViewport, useMobileViewport } from "../../hooks/useMobileViewport.js";
import { getLocalizedName } from "../../i18n/localize.js";
import {
  filterPriceRows,
  sortPriceRows,
  summarizeCommodityDistribution,
} from "../../utils/price.js";

export function Commodity() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const { data } = useData();
  const { selectedCrop, setSelectedCrop } = useSelectedCrop();
  const isMobile = useMobileViewport();
  const isCompact = useCompactViewport();

  const defaultDate = data.metadata?.max_arrival_date || data.dates[0] || "all";

  const [filters, setFilters] = useState({
    date: defaultDate,
    commodity: selectedCrop,
    district: "all",
    variety: "all",
    grade: "all",
  });
  const [sortKey, setSortKey] = useState("modal_price");
  const [sortDir, setSortDir] = useState("desc");
  const [page, setPage] = useState(1);

  const effectiveFilters = useMemo(
    () => ({ ...filters, commodity: selectedCrop }),
    [filters, selectedCrop]
  );

  const filteredRows = useMemo(
    () => filterPriceRows(data.rows, effectiveFilters),
    [data.rows, effectiveFilters]
  );

  const distribution = useMemo(
    () => summarizeCommodityDistribution(filteredRows),
    [filteredRows]
  );

  const sortedRows = useMemo(
    () => sortPriceRows(filteredRows, sortKey, sortDir),
    [filteredRows, sortKey, sortDir]
  );

  const chartData = useMemo(() => {
    const mapped = distribution.map((entry) => {
      const market = getLocalizedName("markets", entry.market_name, lang);
      const variety = getLocalizedName(
        "varieties",
        entry.variety,
        lang,
        t("unspecified")
      );
      const grade = getLocalizedName(
        "grades",
        entry.grade,
        lang,
        t("unspecified")
      );
      return {
        ...entry,
        entryLabel: `${market} (${variety} / ${grade})`,
        shortLabel: market.length > 15 ? `${market.slice(0, 14)}…` : market,
      };
    });
    return isMobile ? mapped.slice(0, MOBILE_DISTRIBUTION_LIMIT) : mapped;
  }, [distribution, lang, t, isMobile]);

  function handleFilterChange(nextFilters) {
    if (nextFilters.commodity && nextFilters.commodity !== selectedCrop) {
      setSelectedCrop(nextFilters.commodity);
    }
    setFilters(nextFilters);
    setPage(1);
  }

  function handleReset() {
    setFilters({
      date: defaultDate,
      commodity: selectedCrop,
      district: "all",
      variety: "all",
      grade: "all",
    });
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
        <h1 className="page-title">
          {t(
            isCompact
              ? "analyst.commodity.titleShort"
              : "analyst.commodity.title"
          )}
        </h1>
        <p className="page-subtitle">{t("analyst.commodity.description")}</p>
      </header>

      <div className="page-stack">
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

            <section className="card">
              {chartData.length === 0 ? (
                <EmptyState
                  title={t("status.emptyTitle")}
                  description={t("status.emptyDescription")}
                  actionLabel={t("status.clearFilters")}
                  onAction={handleReset}
                />
              ) : (
                <figure className="chart-figure">
                  <figcaption>
                    <h2 className="section-title">
                      {t("analyst.commodity.distributionTitle")}
                    </h2>
                    <p className="chart-caption">
                      {t("analyst.commodity.distributionSubtitle")} ·{" "}
                      {t("analyst.commodity.nullMinMaxNote")}
                    </p>
                  </figcaption>

                  <div className="chart-box chart-box--tall">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={chartData}
                        margin={{ top: 8, right: 16, left: 8, bottom: 40 }}
                      >
                        <CartesianGrid
                          strokeDasharray="3 3"
                          stroke="var(--chart-grid)"
                          vertical={false}
                        />
                        <XAxis
                          dataKey="shortLabel"
                          interval={0}
                          angle={-20}
                          textAnchor="end"
                          height={65}
                          tick={CHART_AXIS_TICK_STYLE}
                          axisLine={{ stroke: "var(--chart-axis)" }}
                          tickLine={false}
                        />
                        <YAxis
                          tick={{
                            ...CHART_AXIS_TICK_STYLE,
                            fontFamily: "var(--font-mono)",
                          }}
                          axisLine={false}
                          tickLine={false}
                        />
                        <Tooltip
                          content={<ChartTooltip />}
                          labelFormatter={(_, payload) =>
                            payload?.[0]?.payload?.entryLabel || ""
                          }
                        />
                        <Legend />
                        <Bar
                          dataKey="min_price"
                          name={t("analyst.commodity.minSeries")}
                          fill="var(--chart-neutral-strong)"
                          radius={[3, 3, 0, 0]}
                        />
                        <Bar
                          dataKey="modal_price"
                          name={t("analyst.commodity.modalSeries")}
                          fill="var(--chart-1)"
                          radius={[3, 3, 0, 0]}
                        />
                        <Bar
                          dataKey="max_price"
                          name={t("analyst.commodity.maxSeries")}
                          fill="var(--chart-2)"
                          radius={[3, 3, 0, 0]}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </figure>
              )}
            </section>

            <section className="card">
              <div className="section-header">
                <h2 className="section-title">{t("analyst.commodity.tableTitle")}</h2>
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
                filters={effectiveFilters}
                initialMobileCount={MOBILE_LIST_INITIAL}
                stepCount={MOBILE_LIST_STEP}
              />
            </section>
      </div>
    </div>
  );
}
