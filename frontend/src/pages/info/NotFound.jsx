import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Home, Table } from "lucide-react";

export function NotFound() {
  const { t, i18n } = useTranslation();
  const isTamil = i18n.language !== "en";

  return (
    <section className="card info-not-found" aria-labelledby="not-found-title">
      <div className="info-not-found-code tabular-nums">
        {t("infoPages.notFound.code")}
      </div>
      <h1
        id="not-found-title"
        className={`info-not-found-title${isTamil ? " font-tamil" : ""}`}
      >
        {t("infoPages.notFound.title")}
      </h1>
      <p className={`info-not-found-sub${isTamil ? " font-tamil" : ""}`}>
        {t("infoPages.notFound.subtitle")}
      </p>
      <div className="info-not-found-actions">
        <Link to="/" className="btn btn-primary">
          <Home size={16} aria-hidden="true" />
          {t("infoPages.notFound.dashboardBtn")}
        </Link>
        <Link to="/prices" className="btn btn-outline">
          <Table size={16} aria-hidden="true" />
          {t("infoPages.notFound.pricesBtn")}
        </Link>
      </div>
    </section>
  );
}
