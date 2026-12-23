import { useTranslation } from "react-i18next";

export function LoadingState() {
  const { t } = useTranslation();

  return (
    <div className="loading-skeleton-page" role="status" aria-live="polite">
      <div className="loading-skeleton-header">
        <span className="sr-only">{t("status.loading")}</span>
        <div className="skeleton-line skeleton-line--title" aria-hidden="true" />
        <div className="skeleton-line skeleton-line--subtitle" aria-hidden="true" />
      </div>
      <div className="crop-grid" aria-hidden="true">
        {Array.from({ length: 6 }).map((_, idx) => (
          <div key={idx} className="skeleton-tile">
            <div className="skeleton-line skeleton-line--short" />
            <div className="skeleton-line skeleton-line--price" />
            <div className="skeleton-line skeleton-line--meta" />
          </div>
        ))}
      </div>
    </div>
  );
}
