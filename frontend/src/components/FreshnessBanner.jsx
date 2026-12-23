import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Alert, AlertDescription } from "@tamildesignsystem/react";
import { AlertTriangleIcon, ClockIcon, InfoIcon } from "./Icons.jsx";
import {
  formatDateDisplay,
  formatShortDateDisplay,
  formatUtcTimestamp,
  isSampleFixture,
  isSnapshotStale,
} from "../utils/format.js";

export function FreshnessBanner({ metadata, unresolvedMarketRowsCount = 0 }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const [detailsOpen, setDetailsOpen] = useState(false);

  if (!metadata) return null;

  const maxDate = metadata.max_arrival_date;
  const stale = isSnapshotStale(maxDate);
  const sample = isSampleFixture(metadata);
  const shortDate = formatShortDateDisplay(maxDate, lang);

  return (
    <section
      className="status-region"
      aria-label={t("status.latestDateLabel")}
    >
      <div
        className={`freshness-bar freshness-bar--slim ${stale ? "freshness-bar--stale" : ""}`}
      >
        <button
          type="button"
          className="freshness-compact-trigger"
          aria-expanded={detailsOpen}
          aria-label={t("status.snapshotInfoToggle")}
          onClick={() => setDetailsOpen((prev) => !prev)}
        >
          <span className="freshness-compact-label">
            {sample || stale ? (
              <AlertTriangleIcon size={14} />
            ) : (
              <ClockIcon size={14} />
            )}
            <span className={lang === "ta" ? "font-tamil tamil-label" : ""}>
              {sample
                ? t("status.sampleBadgeShort", { date: shortDate })
                : t("status.staleBannerShort", { date: shortDate })}
            </span>
          </span>
          <InfoIcon size={14} />
        </button>
      </div>

      {detailsOpen ? (
        <Alert variant={sample || stale ? "warning" : "info"} role="status">
          <AlertTriangleIcon size={16} />
          <AlertDescription className={lang === "ta" ? "font-tamil tamil-body" : ""}>
            {sample ? (
              <div>
                {t("status.sampleBannerBody", {
                  batchId: metadata.source_batch_id,
                })}
              </div>
            ) : null}
            <div>
              {t("status.latestDateLabel")}:{" "}
              <strong>{formatDateDisplay(maxDate, lang)}</strong>
            </div>
            <div>
              {t("status.generatedAtLabel")}:{" "}
              <strong>{formatUtcTimestamp(metadata.generated_at_utc, lang)}</strong>
            </div>
            {stale ? (
              <div>{t("status.staleBanner", { date: maxDate })}</div>
            ) : null}
          </AlertDescription>
        </Alert>
      ) : null}

      {unresolvedMarketRowsCount > 0 ? (
        <Alert variant="warning" role="status">
          <AlertTriangleIcon size={16} />
          <AlertDescription className={lang === "ta" ? "font-tamil tamil-body" : ""}>
            {t("status.unresolvedRowsNote", {
              count: unresolvedMarketRowsCount,
            })}
          </AlertDescription>
        </Alert>
      ) : null}
    </section>
  );
}
