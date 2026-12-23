import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { ArrowUpRight, Sprout } from "lucide-react";
import { useData } from "../../context/DataContext.jsx";
import { Pagination } from "../../components/Pagination.jsx";
import { TOP_CHART_LIMIT } from "../../config/defaults.js";
import { useCompactViewport } from "../../hooks/useMobileViewport.js";
import { getLocalizedName } from "../../i18n/localize.js";
import { formatINR, formatNumber, getQuintalUnit } from "../../utils/format.js";
import { getQualityCoverage, summarizeByDistrict } from "../../utils/price.js";

const OVERVIEW_PAGE_SIZE = 10;
const PILL_BAR_COUNT = 7;

export function Overview() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const isCompact = useCompactViewport();
  const { data } = useData();
  const [page, setPage] = useState(1);
  const [hoveredDistrict, setHoveredDistrict] = useState(null);

  const coverage = useMemo(
    () => getQualityCoverage(data.markets, data.rows),
    [data.markets, data.rows]
  );

  const reportingPct = coverage.total
    ? Math.round((coverage.reportingMarkets / coverage.total) * 100)
    : 0;
  const verifiedPct = coverage.total
    ? Math.round((coverage.verified / coverage.total) * 100)
    : 0;
  const nonReportingCount = Math.max(
    0,
    coverage.total - coverage.reportingMarkets
  );

  const topCrops = useMemo(() => {
    const byCrop = new Map();
    for (const row of data.rows) {
      if (!row.commodity) continue;
      if (!byCrop.has(row.commodity)) {
        byCrop.set(row.commodity, {
          markets: new Set(),
          observations: 0,
        });
      }
      const bucket = byCrop.get(row.commodity);
      bucket.markets.add(row.market_id);
      bucket.observations += 1;
    }

    return Array.from(byCrop.entries())
      .map(([commodity, stats]) => ({
        commodity,
        label: getLocalizedName("commodities", commodity, lang),
        reportingMarkets: stats.markets.size,
        observations: stats.observations,
      }))
      .sort(
        (a, b) =>
          b.reportingMarkets - a.reportingMarkets ||
          b.observations - a.observations ||
          a.commodity.localeCompare(b.commodity)
      );
  }, [data.rows, lang]);

  const topDistricts = useMemo(() => {
    const byDistrict = new Map();
    for (const row of data.rows) {
      if (!row.district) continue;
      if (!byDistrict.has(row.district)) {
        byDistrict.set(row.district, new Set());
      }
      byDistrict.get(row.district).add(row.market_id);
    }

    return Array.from(byDistrict.entries())
      .map(([district, markets]) => ({
        district,
        label: getLocalizedName("districts", district, lang),
        reportingMarkets: markets.size,
      }))
      .sort(
        (a, b) =>
          b.reportingMarkets - a.reportingMarkets ||
          a.district.localeCompare(b.district)
      )
      .slice(0, 10);
  }, [data.rows, lang]);

  const pillDistricts = topDistricts.slice(0, PILL_BAR_COUNT);
  const maxDistrictMarkets = pillDistricts[0]?.reportingMarkets || 1;
  const activeDistrictItem =
    pillDistricts.find((item) => item.district === hoveredDistrict) ||
    pillDistricts[0] ||
    null;
  const topCropsList = topCrops.slice(0, Math.min(5, TOP_CHART_LIMIT));
  const maxCropMarkets = topCropsList[0]?.reportingMarkets || 1;

  const districtSpreads = useMemo(() => {
    return summarizeByDistrict(data.rows)
      .filter((item) => Number.isFinite(item.priceSpread) && item.priceSpread > 0)
      .map((item) => ({
        ...item,
        label: getLocalizedName("districts", item.district, lang),
      }))
      .sort((a, b) => b.priceSpread - a.priceSpread)
      .slice(0, 6);
  }, [data.rows, lang]);
  const maxSpread = districtSpreads[0]?.priceSpread || 1;
  const quintalUnit = getQuintalUnit(lang);

  const totalPages = Math.max(1, Math.ceil(topCrops.length / OVERVIEW_PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pagedCrops = topCrops.slice(
    (safePage - 1) * OVERVIEW_PAGE_SIZE,
    safePage * OVERVIEW_PAGE_SIZE
  );

  // Semicircle gauge geometry (r = 76, arc length = pi * r)
  const gaugeRadius = 76;
  const gaugeArcLength = Math.PI * gaugeRadius;
  const reportingOffset = gaugeArcLength * (1 - reportingPct / 100);
  const verifiedOffset = gaugeArcLength * (1 - verifiedPct / 100);

  const statCards = [
    {
      id: "active-markets",
      label: t("analyst.overview.activeVsTotalMarkets"),
      value: `${formatNumber(coverage.reportingMarkets, lang)} / ${formatNumber(coverage.total, lang)}`,
      meta: `${formatNumber(reportingPct, lang)}%`,
      to: "/analyst/quality",
      hero: true,
    },
    {
      id: "commodities",
      label: t("analyst.overview.cropsCount"),
      value: formatNumber(data.commodities.length, lang),
      meta: t("analyst.overview.reportingMarketsAxis"),
      to: "/analyst/commodity",
      hero: false,
    },
    {
      id: "districts",
      label: t("analyst.overview.districtsCount"),
      value: formatNumber(data.districts.length, lang),
      meta: t("nav.district"),
      to: "/analyst/district",
      hero: false,
    },
    {
      id: "observations",
      label: t("analyst.overview.observationsCount"),
      value: formatNumber(data.rows.length, lang),
      meta: t("nav.prices"),
      to: "/prices",
      hero: false,
    },
  ];

  const barTone = (index) => {
    if (index === 0) return "is-peak";
    if (index === 1) return "is-mid";
    if (index === 2) return "is-light";
    return "is-hatch";
  };

  return (
    <div className="page-stack analyst-overview">
      <header className="analyst-header">
        <div className="analyst-header-copy">
          <h1 className="page-title">
            {t(isCompact ? "analyst.overview.titleShort" : "analyst.overview.title")}
          </h1>
          <p className="page-subtitle">{t("analyst.overview.description")}</p>
        </div>
        <div className="analyst-header-actions">
          <Link to="/analyst/quality" className="btn btn-primary analyst-action-btn">
            {t("nav.quality")}
            <ArrowUpRight size={15} aria-hidden="true" />
          </Link>
          <Link to="/prices" className="btn btn-outline analyst-action-btn">
            {t("nav.prices")}
          </Link>
        </div>
      </header>

      <section
        className="analyst-stat-grid"
        aria-label={t("analyst.overview.title")}
      >
        {statCards.map((card) => (
          <Link
            key={card.id}
            to={card.to}
            className={`analyst-stat-card${card.hero ? " analyst-stat-card--hero" : ""}`}
          >
            <div className="analyst-stat-top">
              <span className="analyst-stat-label">{card.label}</span>
              <span className="analyst-stat-arrow" aria-hidden="true">
                <ArrowUpRight size={15} />
              </span>
            </div>
            <div className="analyst-stat-value tabular-nums">{card.value}</div>
            <div className="analyst-stat-meta">{card.meta}</div>
          </Link>
        ))}
      </section>

      <div className="analyst-bento-grid">
        <div className="analyst-main-stack">
          <section className="card analyst-bars-card">
            <div className="analyst-card-head">
              <div>
                <h2 className="section-title">
                  {t("analyst.overview.topDistrictsTitle")}
                </h2>
                <p className="chart-caption">
                  {t("analyst.overview.topDistrictsSubtitle")}
                </p>
              </div>
              <span className="analyst-pill-badge tabular-nums">
                {activeDistrictItem
                  ? `${activeDistrictItem.label}: ${formatNumber(activeDistrictItem.reportingMarkets, lang)}`
                  : `${t("nav.district")}: ${formatNumber(topDistricts.length, lang)}`}
              </span>
            </div>

            <div
              className="analyst-pill-chart"
              role="list"
              aria-label={t("analyst.overview.topDistrictsTitle")}
            >
              {pillDistricts.map((item, idx) => {
                const pct = Math.max(
                  18,
                  Math.round((item.reportingMarkets / maxDistrictMarkets) * 100)
                );
                const isActive =
                  hoveredDistrict === item.district ||
                  (hoveredDistrict === null && idx === 0);
                const shortLabel =
                  item.label.length > 9 ? `${item.label.slice(0, 8)}…` : item.label;

                return (
                  <div
                    key={item.district}
                    className="analyst-pill-col"
                    role="listitem"
                    tabIndex={0}
                    onMouseEnter={() => setHoveredDistrict(item.district)}
                    onMouseLeave={() => setHoveredDistrict(null)}
                    onFocus={() => setHoveredDistrict(item.district)}
                    onBlur={() => setHoveredDistrict(null)}
                  >
                    <div className="analyst-pill-track">
                      <div
                        className={`analyst-pill-bar ${barTone(idx)}${isActive ? " is-active" : ""}`}
                        style={{ height: `${pct}%` }}
                      >
                        <span className="analyst-pill-tip tabular-nums">
                          {formatNumber(item.reportingMarkets, lang)}
                        </span>
                      </div>
                    </div>
                    <span className="analyst-pill-label" title={item.label}>
                      {shortLabel}
                    </span>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="card analyst-spread-card">
            <div className="analyst-card-head">
              <div>
                <h2 className="section-title">
                  {t("analyst.overview.districtSpreadTitle")}
                </h2>
                <p className="chart-caption">
                  {t("analyst.overview.districtSpreadSubtitle")}
                </p>
              </div>
              <Link to="/analyst/district" className="analyst-mini-link">
                <ArrowUpRight size={14} aria-hidden="true" />
              </Link>
            </div>

            <ol className="analyst-spread-list">
              {districtSpreads.map((item, idx) => {
                const pct = Math.max(
                  8,
                  Math.round((item.priceSpread / maxSpread) * 100)
                );
                return (
                  <li key={item.district} className="analyst-spread-item">
                    <div className="analyst-spread-head">
                      <span className="analyst-spread-label">{item.label}</span>
                      <span className="analyst-spread-value tabular-nums">
                        {formatINR(item.priceSpread)} / {quintalUnit}
                      </span>
                    </div>
                    <div className="analyst-spread-track" aria-hidden="true">
                      <div
                        className={`analyst-spread-fill${idx === 0 ? " is-peak" : ""}`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </li>
                );
              })}
            </ol>
          </section>
        </div>

        <div className="analyst-side-stack">
          <section className="card analyst-gauge-card">
            <div className="analyst-card-head">
              <h2 className="section-title">{t("analyst.quality.title")}</h2>
              <Link to="/analyst/quality" className="analyst-mini-link">
                <ArrowUpRight size={14} aria-hidden="true" />
              </Link>
            </div>

            <div className="analyst-gauge-wrap">
              <svg
                viewBox="0 0 200 116"
                className="analyst-gauge-svg"
                role="img"
                aria-label={`${t("analyst.quality.reportingMarkets")}: ${reportingPct}%`}
              >
                <defs>
                  <pattern
                    id="analyst-gauge-hatch"
                    width="8"
                    height="8"
                    patternTransform="rotate(45)"
                    patternUnits="userSpaceOnUse"
                  >
                    <line
                      x1="0"
                      y1="0"
                      x2="0"
                      y2="8"
                      stroke="currentColor"
                      strokeWidth="3"
                      className="analyst-hatch-line"
                    />
                  </pattern>
                </defs>
                <path
                  d="M 24 98 A 76 76 0 0 1 176 98"
                  fill="none"
                  stroke="url(#analyst-gauge-hatch)"
                  strokeWidth="22"
                  strokeLinecap="round"
                />
                <path
                  d="M 24 98 A 76 76 0 0 1 176 98"
                  fill="none"
                  className="analyst-gauge-arc-verified"
                  strokeWidth="22"
                  strokeLinecap="round"
                  strokeDasharray={gaugeArcLength}
                  strokeDashoffset={verifiedOffset}
                />
                <path
                  d="M 24 98 A 76 76 0 0 1 176 98"
                  fill="none"
                  className="analyst-gauge-arc-reporting"
                  strokeWidth="22"
                  strokeLinecap="round"
                  strokeDasharray={gaugeArcLength}
                  strokeDashoffset={reportingOffset}
                />
              </svg>
              <div className="analyst-gauge-center">
                <div className="analyst-gauge-pct tabular-nums">
                  {formatNumber(reportingPct, lang)}%
                </div>
                <div className="analyst-gauge-sub">
                  {t("analyst.quality.reportingMarkets")}
                </div>
              </div>
            </div>

            <ul className="analyst-gauge-legend">
              <li>
                <span className="analyst-legend-dot is-reporting" aria-hidden="true" />
                <span className="analyst-legend-name">
                  {t("analyst.quality.reportingMarkets")}
                </span>
                <span className="analyst-legend-val tabular-nums">
                  {formatNumber(coverage.reportingMarkets, lang)}
                </span>
              </li>
              <li>
                <span className="analyst-legend-dot is-verified" aria-hidden="true" />
                <span className="analyst-legend-name">
                  {t("analyst.quality.verifiedStatus")}
                </span>
                <span className="analyst-legend-val tabular-nums">
                  {formatNumber(coverage.verified, lang)}
                </span>
              </li>
              <li>
                <span className="analyst-legend-dot is-empty" aria-hidden="true" />
                <span className="analyst-legend-name">
                  {t("analyst.quality.needsReviewStatus")}
                </span>
                <span className="analyst-legend-val tabular-nums">
                  {formatNumber(
                    coverage.needsReview ?? nonReportingCount,
                    lang
                  )}
                </span>
              </li>
            </ul>
          </section>

          <section className="card analyst-list-card">
            <div className="analyst-card-head">
              <h2 className="section-title">
                {t("analyst.overview.topCropsTitle")}
              </h2>
              <Link to="/analyst/commodity" className="analyst-mini-link">
                <ArrowUpRight size={14} aria-hidden="true" />
              </Link>
            </div>

            <ul className="analyst-crop-list">
              {topCropsList.map((item) => {
                const cropPct = Math.max(
                  12,
                  Math.round((item.reportingMarkets / maxCropMarkets) * 100)
                );
                return (
                  <li key={item.commodity}>
                    <Link
                      to="/analyst/commodity"
                      state={{ commodity: item.commodity }}
                      className="analyst-crop-row"
                    >
                      <span className="analyst-crop-icon" aria-hidden="true">
                        <Sprout size={15} />
                      </span>
                      <span className="analyst-crop-body">
                        <span className="analyst-crop-name">{item.label}</span>
                        <span className="analyst-crop-meter" aria-hidden="true">
                          <span
                            className="analyst-crop-meter-fill"
                            style={{ width: `${cropPct}%` }}
                          />
                        </span>
                      </span>
                      <span className="analyst-crop-badge tabular-nums">
                        {formatNumber(item.reportingMarkets, lang)}
                      </span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          </section>
        </div>
      </div>

      <section className="card">
        <div className="section-header">
          <h2 className="section-title">{t("analyst.overview.tableTitle")}</h2>
        </div>

        {isCompact ? (
          <div className="price-card-list">
            {pagedCrops.map((item) => (
              <article key={item.commodity} className="price-row-card">
                <div className="price-row-top">
                  <div className="price-row-market">{item.label}</div>
                  <div className="price-row-modal tabular-nums">
                    {formatNumber(item.reportingMarkets, lang)}
                  </div>
                </div>
                <div className="price-row-date">
                  {t("analyst.overview.reportingMarketsAxis")}
                </div>
              </article>
            ))}
          </div>
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">{t("table.commodity")}</th>
                  <th scope="col" className="num-col">
                    {t("analyst.overview.reportingMarketsAxis")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {pagedCrops.map((item) => (
                  <tr key={item.commodity}>
                    <td className="col-nowrap">{item.label}</td>
                    <td className="num-col tabular-nums">
                      {formatNumber(item.reportingMarkets, lang)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <Pagination
          page={safePage}
          totalPages={totalPages}
          pageSize={OVERVIEW_PAGE_SIZE}
          totalItems={topCrops.length}
          onPageChange={setPage}
        />
      </section>
    </div>
  );
}
