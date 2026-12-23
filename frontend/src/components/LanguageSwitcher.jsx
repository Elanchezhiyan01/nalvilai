import { useTranslation } from "react-i18next";
import { setAppLanguage } from "../i18n/index.js";

/**
 * Dual-script sliding toggle ("த" ⇄ "A") sized to match the 36px header controls.
 */
export function LanguageSwitcher({ compact = false }) {
  const { t, i18n } = useTranslation();
  const currentLang = i18n.language === "en" ? "en" : "ta";
  const isEnglish = currentLang === "en";
  const nextLang = isEnglish ? "ta" : "en";

  const handleToggle = () => {
    setAppLanguage(nextLang);
  };

  if (compact) {
    return (
      <button
        type="button"
        onClick={handleToggle}
        className={`script-switch${isEnglish ? " is-en" : ""}`}
        aria-label={`${t("app.languageSwitchLabel")}: ${
          isEnglish ? t("app.tamilLabel") : t("app.englishLabel")
        }`}
        aria-pressed={isEnglish}
        title={isEnglish ? t("app.tamilLabel") : t("app.englishLabel")}
      >
        <span className="script-switch-thumb" aria-hidden="true" />
        <span className="script-switch-glyph font-tamil" aria-hidden="true">
          த
        </span>
        <span className="script-switch-glyph script-switch-glyph--en" aria-hidden="true">
          EN
        </span>
      </button>
    );
  }

  return (
    <button
      type="button"
      onClick={handleToggle}
      className="lang-toggle-btn lang-toggle-btn--full"
      aria-label={t("app.languageSwitchLabel")}
    >
      <span className={`script-switch script-switch--mini${isEnglish ? " is-en" : ""}`} aria-hidden="true">
        <span className="script-switch-thumb" />
        <span className="script-switch-glyph font-tamil">த</span>
        <span className="script-switch-glyph script-switch-glyph--en">EN</span>
      </span>
      <span className={nextLang === "ta" ? "font-tamil tamil-label" : ""} lang={nextLang}>
        {isEnglish ? t("app.tamilLabel") : t("app.englishLabel")}
      </span>
    </button>
  );
}
