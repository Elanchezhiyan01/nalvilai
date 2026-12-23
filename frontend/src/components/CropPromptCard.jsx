import { useTranslation } from "react-i18next";
import { SearchIcon } from "./Icons.jsx";
import { QUICK_PICK_CHIPS_LIMIT } from "../config/defaults.js";
import { useCompactViewport } from "../hooks/useMobileViewport.js";
import { getLocalizedName } from "../i18n/localize.js";

/**
 * Shared prompt shown on crop-required pages before the user selects a crop.
 */
export function CropPromptCard({ commodities = [], onSelectCrop }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const isTamil = lang === "ta";
  const isCompact = useCompactViewport();
  const textClass = isTamil ? "font-tamil tamil-body" : "";
  const labelClass = isTamil ? "font-tamil tamil-label" : "";

  return (
    <div className="idle-discovery-card" role="status">
      <div className="idle-discovery-head">
        <span className="idle-discovery-icon" aria-hidden="true">
          <SearchIcon size={18} />
        </span>
        <div>
          <h2 className={`idle-discovery-title ${isTamil ? "font-tamil tamil-heading" : ""}`}>
            {t(isCompact ? "filters.selectCropShort" : "filters.selectCrop")}
          </h2>
          <p className={`idle-discovery-body ${textClass}`}>
            {t("farmer.prices.idleBodyShort")}
          </p>
        </div>
      </div>

      {commodities.length > 0 && onSelectCrop ? (
        <div className="idle-quick-section">
          <span className={`idle-quick-label ${labelClass}`}>
            {t(
              isCompact
                ? "farmer.prices.quickPickCropsShort"
                : "farmer.prices.quickPickCrops"
            )}
          </span>
          <div className="quick-chips-row">
            {[...commodities]
              .sort(
                (a, b) =>
                  Number(b?.observation_count ?? 0) -
                  Number(a?.observation_count ?? 0)
              )
              .slice(0, QUICK_PICK_CHIPS_LIMIT)
              .map((item) => {
                const crop = typeof item === "string" ? item : item.commodity;
                return (
                  <button
                    key={crop}
                    type="button"
                    className={`crop-chip ${labelClass}`}
                    onClick={() => onSelectCrop(crop)}
                  >
                    {getLocalizedName("commodities", crop, lang)}
                  </button>
                );
              })}
          </div>
        </div>
      ) : null}
    </div>
  );
}
