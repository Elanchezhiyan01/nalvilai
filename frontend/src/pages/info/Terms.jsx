import { useTranslation } from "react-i18next";
import { InfoPageLayout } from "../../components/InfoPageLayout.jsx";

export function Terms() {
  const { t } = useTranslation();

  return (
    <InfoPageLayout
      title={t("infoPages.terms.title")}
      subtitle={t("infoPages.terms.subtitle")}
    >
      <section className="card info-card">
        <h2 className="section-title">{t("infoPages.terms.estimateTitle")}</h2>
        <p className="info-body">{t("infoPages.terms.estimateBody")}</p>
      </section>

      <section className="card info-card">
        <h2 className="section-title">{t("infoPages.terms.calcTitle")}</h2>
        <p className="info-body">{t("infoPages.terms.calcBody")}</p>
      </section>

      <section className="card info-card">
        <h2 className="section-title">
          {t("infoPages.terms.availabilityTitle")}
        </h2>
        <p className="info-body">{t("infoPages.terms.availabilityBody")}</p>
      </section>

      <section className="card info-card">
        <h2 className="section-title">{t("infoPages.terms.sourceTitle")}</h2>
        <p className="info-body">{t("infoPages.terms.sourceBody")}</p>
      </section>
    </InfoPageLayout>
  );
}
