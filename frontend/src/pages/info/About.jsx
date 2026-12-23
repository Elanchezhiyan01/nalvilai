import { useTranslation } from "react-i18next";
import { InfoPageLayout } from "../../components/InfoPageLayout.jsx";

export function About() {
  const { t } = useTranslation();

  return (
    <InfoPageLayout
      title={t("infoPages.about.title")}
      subtitle={t("infoPages.about.subtitle")}
    >
      <section className="card info-card">
        <h2 className="section-title">{t("infoPages.about.missionTitle")}</h2>
        <p className="info-body">{t("infoPages.about.missionBody")}</p>
      </section>

      <section className="card info-card">
        <h2 className="section-title">{t("infoPages.about.audienceTitle")}</h2>
        <ul className="info-list">
          <li>{t("infoPages.about.audienceFarmers")}</li>
          <li>{t("infoPages.about.audienceTraders")}</li>
          <li>{t("infoPages.about.audienceAnalysts")}</li>
        </ul>
      </section>

      <section className="card info-card">
        <h2 className="section-title">{t("infoPages.about.sourceTitle")}</h2>
        <p className="info-body">{t("infoPages.about.sourceBody")}</p>
      </section>

      <section className="card info-card">
        <h2 className="section-title">{t("infoPages.about.unitsTitle")}</h2>
        <ul className="info-list">
          <li>{t("infoPages.about.unitsQuintal")}</li>
          <li>{t("infoPages.about.unitsModal")}</li>
        </ul>
      </section>
    </InfoPageLayout>
  );
}
