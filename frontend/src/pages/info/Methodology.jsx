import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { ArrowUpRight } from "lucide-react";
import { InfoPageLayout } from "../../components/InfoPageLayout.jsx";

export function Methodology() {
  const { t } = useTranslation();

  return (
    <InfoPageLayout
      title={t("infoPages.methodology.title")}
      subtitle={t("infoPages.methodology.subtitle")}
    >
      <section className="card info-card">
        <h2 className="section-title">
          {t("infoPages.methodology.verifyTitle")}
        </h2>
        <p className="info-body">{t("infoPages.methodology.verifyBody")}</p>
      </section>

      <section className="card info-card">
        <h2 className="section-title">
          {t("infoPages.methodology.missingTitle")}
        </h2>
        <p className="info-body">{t("infoPages.methodology.missingBody")}</p>
        <div className="info-action-row">
          <Link to="/analyst/quality" className="btn btn-outline">
            {t("nav.quality")}
            <ArrowUpRight size={15} aria-hidden="true" />
          </Link>
        </div>
      </section>

      <section className="card info-card">
        <h2 className="section-title">
          {t("infoPages.methodology.rankingTitle")}
        </h2>
        <p className="info-body">{t("infoPages.methodology.rankingBody")}</p>
      </section>

      <section className="card info-card">
        <h2 className="section-title">
          {t("infoPages.methodology.calcTitle")}
        </h2>
        <p className="info-body">{t("infoPages.methodology.calcBody")}</p>
      </section>
    </InfoPageLayout>
  );
}
