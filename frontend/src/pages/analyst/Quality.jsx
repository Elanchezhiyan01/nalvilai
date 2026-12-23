import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Badge } from "@tamildesignsystem/react";
import { useData } from "../../context/DataContext.jsx";
import { MetricsStrip } from "../../components/MetricsStrip.jsx";
import { Pagination } from "../../components/Pagination.jsx";
import { EmptyState } from "../../components/EmptyState.jsx";
import { PAGE_SIZE_DEFAULT } from "../../config/defaults.js";
import { useCompactViewport } from "../../hooks/useMobileViewport.js";
import {
  AlertTriangleIcon,
  ShieldCheckIcon,
} from "../../components/Icons.jsx";
import { getCompactMarketName, getLocalizedName } from "../../i18n/localize.js";
import {
  formatDateDisplay,
  formatNumber,
  formatUtcTimestamp,
} from "../../utils/format.js";
import { getQualityCoverage } from "../../utils/price.js";

export function Quality() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const isCompact = useCompactViewport();
  const { data } = useData();
  const [page, setPage] = useState(1);

  const coverage = useMemo(
    () => getQualityCoverage(data.markets, data.rows),
    [data.markets, data.rows]
  );

  const metrics = useMemo(
    () => [
      {
        id: "total",
        label: t("analyst.quality.totalMasterMarkets"),
        value: formatNumber(coverage.total, lang),
      },
      {
        id: "verified",
        label: t("analyst.quality.verifiedMarkets"),
        value: formatNumber(coverage.verified, lang),
        tone: "primary",
      },
      {
        id: "needs-review",
        label: t("analyst.quality.needsReviewMarkets"),
        value: formatNumber(coverage.needsReview, lang),
        tone: coverage.needsReview > 0 ? "warning" : "default",
      },
      {
        id: "reporting",
        label: t("analyst.quality.reportingMarkets"),
        value: formatNumber(coverage.reportingMarkets, lang),
      },
    ],
    [coverage, lang, t]
  );

  const nonReportingSorted = useMemo(() => {
    return [...coverage.nonReportingMarkets].sort(
      (a, b) =>
        String(a.district ?? "").localeCompare(String(b.district ?? "")) ||
        String(a.market_name ?? "").localeCompare(String(b.market_name ?? ""))
    );
  }, [coverage.nonReportingMarkets]);

  const totalPages = Math.max(
    1,
    Math.ceil(nonReportingSorted.length / PAGE_SIZE_DEFAULT)
  );
  const safePage = Math.min(page, totalPages);
  const pagedMarkets = nonReportingSorted.slice(
    (safePage - 1) * PAGE_SIZE_DEFAULT,
    safePage * PAGE_SIZE_DEFAULT
  );

  const { metadata } = data;

  return (
    <div className="page-stack">
      <header className="page-header">
        <h1 className="page-title">
          {t(isCompact ? "analyst.quality.titleShort" : "analyst.quality.title")}
        </h1>
        <p className="page-subtitle">{t("analyst.quality.description")}</p>
      </header>

      <div className="page-stack">
        <MetricsStrip
          items={metrics}
          columns={4}
          ariaLabel={t("analyst.quality.title")}
        />

        <section
          className="inline-meta-strip"
          aria-label={t("analyst.quality.sourceBatchLabel")}
        >
            <div className="inline-meta-item">
              <span className="inline-meta-label">
                {t("analyst.quality.sourceBatchLabel")}
              </span>
              <span className="inline-meta-value mono-meta wrap-anywhere">
                {metadata?.source_batch_id || "—"}
              </span>
            </div>

            <div className="inline-meta-item">
              <span className="inline-meta-label">
                {t("analyst.quality.generatedAtLabel")}
              </span>
              <span className="inline-meta-value mono-meta">
                {formatUtcTimestamp(metadata?.generated_at_utc, lang)}
              </span>
            </div>

            <div className="inline-meta-item">
              <span className="inline-meta-label">
                {t("analyst.quality.snapshotWindowLabel")}
              </span>
              <span className="inline-meta-value mono-meta">
                {formatDateDisplay(metadata?.min_arrival_date, lang)} –{" "}
                {formatDateDisplay(metadata?.max_arrival_date, lang)}
              </span>
            </div>

            <div className="inline-meta-item">
              <span className="inline-meta-label">
                {t("analyst.quality.missingCoordsMarkets")}
              </span>
              <span className="inline-meta-value mono-meta">
                {formatNumber(coverage.missingCoordsCount, lang)}
              </span>
            </div>

            <div className="inline-meta-item">
              <span className="inline-meta-label">
                {t("analyst.quality.nonReportingMarkets")}
              </span>
              <span className="inline-meta-value mono-meta">
                {formatNumber(coverage.nonReportingMarkets.length, lang)}
              </span>
            </div>
          </section>

        <section className="card">
            <div className="section-header">
              <div>
                <h2 className="section-title">
                  {t("analyst.quality.nonReportingTitle")}
                </h2>
                <p className="section-subtitle">
                  {t("analyst.quality.nonReportingSubtitle")}
                </p>
              </div>
            </div>

            {nonReportingSorted.length === 0 ? (
              <EmptyState
                title={t("analyst.quality.nonReportingTitle")}
                description={t("analyst.quality.allReportingEmpty")}
              />
            ) : (
              <>
                {isCompact ? (
                  <div className="price-card-list">
                    {pagedMarkets.map((market) => {
                      const isVerified = market.verification_status === "verified";
                      const hasCoords =
                        Number.isFinite(market.latitude) &&
                        Number.isFinite(market.longitude);
                      const fullMarketName = getLocalizedName(
                        "markets",
                        market.market_name,
                        lang
                      );
                      return (
                        <article key={market.market_id} className="price-row-card">
                          <div className="price-row-top">
                            <div className="price-row-market-block">
                              <div className="price-row-market" title={fullMarketName}>
                                {getCompactMarketName(fullMarketName)}
                              </div>
                              <div className="price-row-district">
                                {getLocalizedName("districts", market.district, lang)}{" "}
                                ·{" "}
                                {getLocalizedName(
                                  "marketTypes",
                                  market.market_type,
                                  lang,
                                  t("unspecified"),
                                  { short: true }
                                )}
                              </div>
                            </div>
                            <Badge
                              variant={isVerified ? "success" : "warning"}
                              className={`rounded-[var(--radius-xs)] ${lang === "ta" ? "font-tamil tamil-label" : ""}`}
                            >
                              {isVerified
                                ? t("analyst.quality.verifiedStatus")
                                : t("analyst.quality.needsReviewStatus")}
                            </Badge>
                          </div>
                          <div className="price-row-date">
                            {hasCoords
                              ? t("analyst.quality.coordsAvailable")
                              : t("analyst.quality.coordsMissingBadge")}
                          </div>
                        </article>
                      );
                    })}
                  </div>
                ) : (
                  <div className="table-scroll">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th scope="col">{t("table.market")}</th>
                          <th scope="col">{t("table.district")}</th>
                          <th scope="col">{t("table.marketType")}</th>
                          <th scope="col">
                            {t("analyst.quality.verificationStatusLabel")}
                          </th>
                          <th scope="col">{t("analyst.quality.coordinatesCol")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {pagedMarkets.map((market) => {
                          const isVerified = market.verification_status === "verified";
                          const hasCoords =
                            Number.isFinite(market.latitude) &&
                            Number.isFinite(market.longitude);

                          return (
                            <tr key={market.market_id}>
                              <td>
                                {getLocalizedName("markets", market.market_name, lang)}
                              </td>
                              <td className="col-nowrap">
                                {getLocalizedName("districts", market.district, lang)}
                              </td>
                              <td className="col-nowrap">
                                {getLocalizedName(
                                  "marketTypes",
                                  market.market_type,
                                  lang,
                                  t("unspecified"),
                                  { short: isCompact }
                                )}
                              </td>
                              <td>
                                <Badge
                                  variant={isVerified ? "success" : "warning"}
                                  className={`rounded-[var(--radius-xs)] ${lang === "ta" ? "font-tamil tamil-label" : ""}`}
                                >
                                  {isVerified ? (
                                    <ShieldCheckIcon size={16} />
                                  ) : (
                                    <AlertTriangleIcon size={16} />
                                  )}
                                  <span>
                                    {isVerified
                                      ? t("analyst.quality.verifiedStatus")
                                      : t("analyst.quality.needsReviewStatus")}
                                  </span>
                                </Badge>
                              </td>
                              <td>
                                {hasCoords ? (
                                  <Badge
                                    variant="secondary"
                                    className={`rounded-[var(--radius-xs)] ${lang === "ta" ? "font-tamil tamil-label" : ""}`}
                                  >
                                    {t("analyst.quality.coordsAvailable")}
                                  </Badge>
                                ) : (
                                  <Badge
                                    variant="warning"
                                    className={`rounded-[var(--radius-xs)] ${lang === "ta" ? "font-tamil tamil-label" : ""}`}
                                  >
                                    <AlertTriangleIcon size={16} />
                                    <span>
                                      {t("analyst.quality.coordsMissingBadge")}
                                    </span>
                                  </Badge>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}

                <Pagination
                  page={safePage}
                  totalPages={totalPages}
                  totalItems={nonReportingSorted.length}
                  pageSize={PAGE_SIZE_DEFAULT}
                  onPageChange={setPage}
                />
              </>
            )}
        </section>
      </div>
    </div>
  );
}
