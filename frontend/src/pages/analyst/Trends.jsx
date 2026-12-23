import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useData } from "../../context/DataContext.jsx";
import { useSelectedCrop } from "../../context/CropSelectionContext.jsx";
import { Filters } from "../../components/Filters.jsx";
import { AlertTriangleIcon } from "../../components/Icons.jsx";
import { ChartTooltip } from "../../components/ChartTooltip.jsx";
import { CHART_AXIS_TICK_STYLE } from "../../config/defaults.js";
import { useCompactViewport } from "../../hooks/useMobileViewport.js";
import { formatDateDisplay, formatNumber } from "../../utils/format.js";
import { filterPriceRows } from "../../utils/price.js";

export function Trends() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const isCompact = useCompactViewport();
  const { data } = useData();
  const { selectedCrop, setSelectedCrop } = useSelectedCrop();

  const distinctDatesCount = Math.min(
    data.dates.length,
    Number(data.metadata?.distinct_dates_count ?? data.dates.length)
  );
  const trendsSupported =
    distinctDatesCount >= 2 && data.dates.length >= 2;

  const [filters, setFilters] = useState({
    commodity: selectedCrop,
    district: "all",
    variety: "all",
    grade: "all",
  });

  const effectiveFilters = useMemo(
    () => ({ ...filters, commodity: selectedCrop }),
    [filters, selectedCrop]
  );

  const seriesData = useMemo(() => {
    if (!trendsSupported) return [];

    const matching = filterPriceRows(data.rows, effectiveFilters);
    const byDate = new Map();

    for (const row of matching) {
      if (!row.arrival_date || !Number.isFinite(row.modal_price)) continue;
      if (!byDate.has(row.arrival_date)) {
        byDate.set(row.arrival_date, []);
      }
      byDate.get(row.arrival_date).push(row.modal_price);
    }

    return Array.from(byDate.entries())
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([date, modals]) => {
        const sum = modals.reduce((acc, v) => acc + v, 0);
        return {
          date,
          label: formatDateDisplay(date, lang),
          avgModal: Math.round(sum / modals.length),
        };
      });
  }, [trendsSupported, data.rows, effectiveFilters, lang]);

  function handleFilterChange(nextFilters) {
    if (nextFilters.commodity && nextFilters.commodity !== selectedCrop) {
      setSelectedCrop(nextFilters.commodity);
    }
    setFilters(nextFilters);
  }

  const formattedDates = data.dates
    .map((d) => formatDateDisplay(d, lang))
    .join(", ");

  return (
    <div className="page-stack">
      <header className="page-header">
        <h1 className="page-title">
          {t(isCompact ? "analyst.trends.titleShort" : "analyst.trends.title")}
        </h1>
        <p className="page-subtitle">{t("analyst.trends.description")}</p>
      </header>

      {!trendsSupported ? (
        <section className="trends-insufficient" role="status">
          <div className="trends-insufficient-header">
            <AlertTriangleIcon size={16} />
            <h2 className="trends-insufficient-title">
              {t("analyst.trends.insufficientTitle")}
            </h2>
          </div>

          <p className="trends-insufficient-body">
            {t("analyst.trends.insufficientBody", {
              count: data.dates.length,
            })}
          </p>

          <div className="trends-date-summary">
            <span className="trends-date-label">
              {t("analyst.trends.distinctDatesLabel")}:
            </span>
            <strong className="mono-meta">
              {formatNumber(data.dates.length, lang)}
            </strong>
            {formattedDates ? (
              <span className="trends-date-list mono-meta">
                ({formattedDates})
              </span>
            ) : null}
          </div>

          <p className="trends-insufficient-note">
            {t("analyst.trends.singleDateNotice")}
          </p>
        </section>
      ) : (
        <div className="page-stack">
          <Filters
            dates={data.dates}
            commodities={data.commodities}
            markets={data.markets}
            rows={data.rows}
            values={effectiveFilters}
            onChange={handleFilterChange}
            showDate={false}
            showCommodity
            showDistrict
            showMarket={false}
            showVariety
            showGrade
            commodityRequired
            compact
          />

          <section className="card">
            <figure className="chart-figure">
              <figcaption>
                <h2 className="section-title">
                  {t("analyst.trends.trendChartTitle")}
                </h2>
                <p className="chart-caption">
                  {t("analyst.trends.trendChartSubtitle")}
                </p>
              </figcaption>

              <div className="chart-box chart-box--tall">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={seriesData}
                    margin={{ top: 8, right: 20, left: 8, bottom: 16 }}
                  >
                    <CartesianGrid
                      strokeDasharray="3 3"
                      stroke="var(--chart-grid)"
                      vertical={false}
                    />
                    <XAxis
                      dataKey="label"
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
                    <Tooltip content={<ChartTooltip />} />
                    <Line
                      type="monotone"
                      dataKey="avgModal"
                      name={t("analyst.trends.avgModalSeries")}
                      stroke="var(--chart-1)"
                      strokeWidth={2}
                      dot={{ r: 4, fill: "var(--chart-1)" }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </figure>
            </section>
        </div>
      )}
    </div>
  );
}
