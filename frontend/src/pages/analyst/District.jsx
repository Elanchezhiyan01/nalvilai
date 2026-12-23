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
import { EmptyState } from "../../components/EmptyState.jsx";
import { ChartTooltip } from "../../components/ChartTooltip.jsx";
import { CHART_AXIS_TICK_STYLE } from "../../config/defaults.js";
import { useCompactViewport } from "../../hooks/useMobileViewport.js";
import { getLocalizedName } from "../../i18n/localize.js";
import { formatNumber } from "../../utils/format.js";
import { PriceValue } from "../../components/PriceValue.jsx";
import { filterPriceRows, summarizeByDistrict } from "../../utils/price.js";

export function District() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const isCompact = useCompactViewport();
  const { data } = useData();
  const { selectedCrop, setSelectedCrop } = useSelectedCrop();

  const defaultDate = data.metadata?.max_arrival_date || data.dates[0] || "all";

  const [filters, setFilters] = useState({
    date: defaultDate,
    commodity: selectedCrop,
    variety: "all",
    grade: "all",
  });

  const effectiveFilters = useMemo(
    () => ({ ...filters, commodity: selectedCrop }),
    [filters, selectedCrop]
  );

  const filteredRows = useMemo(
    () => filterPriceRows(data.rows, effectiveFilters),
    [data.rows, effectiveFilters]
  );

  const districtStats = useMemo(() => {
    return summarizeByDistrict(filteredRows).map((item) => ({
      ...item,
      label: getLocalizedName("districts", item.district, lang),
    }));
  }, [filteredRows, lang]);

  const localizedCrop = getLocalizedName("commodities", selectedCrop, lang);

  function handleFilterChange(nextFilters) {
    if (nextFilters.commodity && nextFilters.commodity !== selectedCrop) {
      setSelectedCrop(nextFilters.commodity);
    }
    setFilters(nextFilters);
  }

  function handleReset() {
    setFilters({
      date: defaultDate,
      commodity: selectedCrop,
      variety: "all",
      grade: "all",
    });
  }

  return (
    <div className="page-stack">
      <header className="page-header">
        <h1 className="page-title">
          {t(
            isCompact
              ? "analyst.district.titleShort"
              : "analyst.district.title"
          )}
        </h1>
        <p className="page-subtitle">{t("analyst.district.description")}</p>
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
          showDistrict={false}
          showMarket={false}
          showVariety
          showGrade
          commodityRequired
          compact
        />

        {districtStats.length === 0 ? (
          <EmptyState
            title={t("status.emptyTitle")}
            description={t("status.emptyDescription")}
            actionLabel={t("status.clearFilters")}
            onAction={handleReset}
          />
        ) : (
          <>
            <section className="card">
              <figure className="chart-figure">
                <figcaption>
                  <h2 className="section-title">
                    {t("analyst.district.chartTitle", { crop: localizedCrop })}
                  </h2>
                  <p className="chart-caption">
                    {t("analyst.district.centralStatNote")}
                  </p>
                </figcaption>

                <div className="chart-box chart-box--tall">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={districtStats}
                      margin={{ top: 8, right: 16, left: 8, bottom: 32 }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 3"
                        stroke="var(--chart-grid)"
                        vertical={false}
                      />
                      <XAxis
                        dataKey="label"
                        interval={0}
                        angle={-20}
                        textAnchor="end"
                        height={60}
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
                      <Legend />
                      <Bar
                        dataKey="minModal"
                        name={t("analyst.district.minModal")}
                        fill="var(--chart-neutral-strong)"
                        radius={[3, 3, 0, 0]}
                      />
                      <Bar
                        dataKey="medianModal"
                        name={t("analyst.district.medianModal")}
                        fill="var(--chart-1)"
                        radius={[3, 3, 0, 0]}
                      />
                      <Bar
                        dataKey="maxModal"
                        name={t("analyst.district.maxModal")}
                        fill="var(--chart-2)"
                        radius={[3, 3, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </figure>
            </section>

            <section className="card">
              <div className="section-header">
                <h2 className="section-title">{t("analyst.district.tableTitle")}</h2>
              </div>

              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th scope="col">{t("table.district")}</th>
                      <th scope="col" className="num-col">
                        {t("analyst.district.reportingMarkets")}
                      </th>
                      <th scope="col" className="num-col">
                        {t("analyst.district.observations")}
                      </th>
                      <th scope="col" className="num-col">
                        {t("analyst.district.minModal")}
                      </th>
                      <th scope="col" className="num-col">
                        {t("analyst.district.medianModal")}
                      </th>
                      <th scope="col" className="num-col">
                        {t("analyst.district.avgModal")}
                      </th>
                      <th scope="col" className="num-col">
                        {t("analyst.district.maxModal")}
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {districtStats.map((item) => (
                      <tr key={item.district}>
                        <td className="col-nowrap">{item.label}</td>
                        <td className="num-col tabular-nums">
                          {formatNumber(item.reportingMarketsCount, lang)}
                        </td>
                        <td className="num-col tabular-nums">
                          {formatNumber(item.observationCount, lang)}
                        </td>
                        <td className="num-col tabular-nums">
                          <PriceValue value={item.minModal} lang={lang} />
                        </td>
                        <td className="num-col tabular-nums">
                          <strong>
                            <PriceValue value={item.medianModal} lang={lang} />
                          </strong>
                        </td>
                        <td className="num-col tabular-nums">
                          <PriceValue value={Math.round(item.avgModal)} lang={lang} />
                        </td>
                        <td className="num-col tabular-nums">
                          <PriceValue value={item.maxModal} lang={lang} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        )}
      </div>
    </div>
  );
}
