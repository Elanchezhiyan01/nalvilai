import { useMemo } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useData } from "../context/DataContext.jsx";
import { useSelectedCrop } from "../context/CropSelectionContext.jsx";
import { getLocalizedName } from "../i18n/localize.js";
import { cropSummaries } from "../utils/price.js";
import { formatKgRate } from "../utils/heroData.js";

export function MarketTicker() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const { data } = useData();
  const { setSelectedCrop } = useSelectedCrop();
  const navigate = useNavigate();
  const location = useLocation();

  const items = useMemo(() => {
    if (!data?.rows?.length) return [];
    return cropSummaries(data.rows)
      .slice(0, 10)
      .map((entry) => ({
        commodity: entry.commodity,
        label: getLocalizedName("commodities", entry.commodity, lang, "", {
          short: lang === "ta",
        }),
        kgText: formatKgRate(entry.bestModal),
      }))
      .filter((entry) => entry.kgText !== "—");
  }, [data?.rows, lang]);

  if (items.length === 0) return null;

  const handlePick = (commodity) => {
    setSelectedCrop(commodity);
    if (location.pathname !== "/") {
      navigate("/");
    }
  };

  // Duplicate list once for seamless continuous CSS marquee loop
  const trackItems = [...items, ...items];

  return (
    <div
      className="market-ticker"
      aria-label={t("hero.tickerLabel")}
    >
      <div className="market-ticker-track">
        {trackItems.map((item, idx) => (
          <button
            key={`${item.commodity}-${idx}`}
            type="button"
            className="market-ticker-item"
            tabIndex={idx < items.length ? 0 : -1}
            aria-hidden={idx >= items.length}
            onClick={() => handlePick(item.commodity)}
          >
            <span className="market-ticker-dot" aria-hidden="true" />
            <span className="market-ticker-name">{item.label}</span>
            <span className="market-ticker-rate tabular-nums">
              ₹{item.kgText} {t("hero.perKgUnitShort")}
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}
