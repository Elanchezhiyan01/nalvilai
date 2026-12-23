import { useTranslation } from "react-i18next";
import { InfoPageLayout } from "../../components/InfoPageLayout.jsx";

const FAQ_KEYS = [
  ["q1", "a1"],
  ["q2", "a2"],
  ["q3", "a3"],
  ["q4", "a4"],
  ["q5", "a5"],
];

export function Help() {
  const { t } = useTranslation();

  return (
    <InfoPageLayout
      title={t("infoPages.help.title")}
      subtitle={t("infoPages.help.subtitle")}
    >
      <div className="info-faq-list">
        {FAQ_KEYS.map(([qKey, aKey], idx) => (
          <details
            key={qKey}
            className="card info-faq-item"
            open={idx === 0}
          >
            <summary className="info-faq-q">
              {t(`infoPages.help.${qKey}`)}
            </summary>
            <p className="info-faq-a">{t(`infoPages.help.${aKey}`)}</p>
          </details>
        ))}
      </div>
    </InfoPageLayout>
  );
}
