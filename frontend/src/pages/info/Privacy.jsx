import { useState } from "react";
import { useTranslation } from "react-i18next";
import { CheckCircle2, Trash2 } from "lucide-react";
import { InfoPageLayout } from "../../components/InfoPageLayout.jsx";

export function Privacy() {
  const { t } = useTranslation();
  const [cleared, setCleared] = useState(false);

  const handleClear = () => {
    try {
      window.localStorage.removeItem("tn_last_crop");
      window.localStorage.removeItem("tn_pinned_crops");
      window.localStorage.removeItem("tn_crop_lang");
      window.localStorage.removeItem("tn_crop_theme");
      window.localStorage.removeItem("i18nextLng");
    } catch {
      // Ignore storage errors in restricted browsing modes
    }
    setCleared(true);
  };

  return (
    <InfoPageLayout
      title={t("infoPages.privacy.title")}
      subtitle={t("infoPages.privacy.subtitle")}
    >
      <section className="card info-card">
        <h2 className="section-title">{t("infoPages.privacy.localTitle")}</h2>
        <p className="info-body">{t("infoPages.privacy.localBody")}</p>
        <ul className="info-list">
          <li>{t("infoPages.privacy.localLang")}</li>
          <li>{t("infoPages.privacy.localTheme")}</li>
          <li>{t("infoPages.privacy.localCrop")}</li>
          <li>{t("infoPages.privacy.localPinned")}</li>
        </ul>
      </section>

      <section className="card info-card">
        <h2 className="section-title">{t("infoPages.privacy.locationTitle")}</h2>
        <p className="info-body">{t("infoPages.privacy.locationBody")}</p>
      </section>

      <section className="card info-card">
        <h2 className="section-title">{t("infoPages.privacy.cookiesTitle")}</h2>
        <p className="info-body">{t("infoPages.privacy.cookiesBody")}</p>
      </section>

      <section className="card info-card">
        <h2 className="section-title">{t("infoPages.privacy.clearTitle")}</h2>
        <p className="info-body">{t("infoPages.privacy.clearBody")}</p>
        <div className="info-action-row">
          <button
            type="button"
            className="btn btn-outline info-clear-btn"
            onClick={handleClear}
          >
            <Trash2 size={15} aria-hidden="true" />
            {t("infoPages.privacy.clearBtn")}
          </button>
          {cleared ? (
            <span className="info-status-ok" role="status">
              <CheckCircle2 size={15} aria-hidden="true" />
              {t("infoPages.privacy.clearDone")}
            </span>
          ) : null}
        </div>
      </section>
    </InfoPageLayout>
  );
}
