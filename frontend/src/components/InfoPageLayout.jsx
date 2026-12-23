import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { ArrowLeft } from "lucide-react";

export function InfoPageLayout({ title, subtitle, children }) {
  const { t, i18n } = useTranslation();
  const isTamil = i18n.language !== "en";

  return (
    <div className="page-stack info-page">
      <div className="info-page-nav">
        <Link to="/" className="info-back-link">
          <ArrowLeft size={16} aria-hidden="true" />
          <span className={isTamil ? "font-tamil" : ""}>
            {t("infoPages.backToDashboard")}
          </span>
        </Link>
      </div>

      <header className="page-header info-page-header">
        <h1 className={`page-title${isTamil ? " font-tamil" : ""}`}>{title}</h1>
        {subtitle ? (
          <p className={`page-subtitle${isTamil ? " font-tamil" : ""}`}>
            {subtitle}
          </p>
        ) : null}
      </header>

      <div className="info-page-sections">{children}</div>
    </div>
  );
}
