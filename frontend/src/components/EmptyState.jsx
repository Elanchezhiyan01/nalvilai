import { useTranslation } from "react-i18next";
import { Button } from "@tamildesignsystem/react";
import { SearchIcon } from "./Icons.jsx";
import { useCompactViewport } from "../hooks/useMobileViewport.js";
import { getLocalizedName } from "../i18n/localize.js";

const DEFAULT_EMPTY_CROPS = ["Tomato", "Onion", "Banana"];

export function EmptyState({
  title,
  description,
  actionLabel,
  onAction,
  onQuickPick,
}) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const isTamil = lang === "ta";
  const isCompact = useCompactViewport();

  return (
    <div className="state-box">
      <SearchIcon size={18} />
      <h2 className={`state-title ${isTamil ? "font-tamil tamil-heading" : ""}`}>
        {title || t("status.emptyTitle")}
      </h2>
      <p className={`state-description ${isTamil ? "font-tamil tamil-body" : ""}`}>
        {description ||
          t(isCompact ? "status.emptyDescriptionShort" : "status.emptyDescription")}
      </p>
      {onQuickPick && (
        <div className="empty-quick-chips" role="group" aria-label={t("farmer.prices.quickPickCrops")}>
          {DEFAULT_EMPTY_CROPS.map((crop) => (
            <button
              key={crop}
              type="button"
              className={`crop-chip ${isTamil ? "font-tamil tamil-label" : ""}`}
              onClick={() => onQuickPick({ commodity: crop })}
            >
              {getLocalizedName("commodities", crop, lang)}
            </button>
          ))}
        </div>
      )}
      {actionLabel && onAction && (
        <Button variant="outline" size="sm" onClick={onAction}>
          <span className={isTamil ? "font-tamil tamil-label" : ""}>
            {actionLabel}
          </span>
        </Button>
      )}
    </div>
  );
}
