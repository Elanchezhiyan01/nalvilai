import { useTranslation } from "react-i18next";
import { getCompactMarketName, getLocalizedName } from "../i18n/localize.js";
import { formatINR } from "../utils/format.js";
import { PriceValue } from "./PriceValue.jsx";

export default function CropTile({
  summary,
  selected = false,
  onSelect,
}) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";

  if (!summary?.commodity) return null;

  const cropLabel = getLocalizedName("commodities", summary.commodity, lang);
  const fullMarketLabel = getLocalizedName(
    "markets",
    summary.bestRow?.market_name,
    lang,
    t("unspecified")
  );
  const compactMarket = getCompactMarketName(fullMarketLabel);
  const perKg =
    lang === "en" && Number.isFinite(summary.bestModal)
      ? formatINR(Number((summary.bestModal / 100).toFixed(2)))
      : null;

  return (
    <button
      type="button"
      className={`crop-tile${selected ? " is-selected" : ""}`}
      aria-pressed={selected}
      onClick={() => onSelect?.(summary.commodity)}
    >
      <div className="crop-tile-head">
        <span className="crop-tile-name">{cropLabel}</span>
        <span className="crop-tile-markets">
          {t("cropTile.marketsCount", { count: summary.marketCount ?? 0 })}
        </span>
      </div>
      <div className="crop-tile-price-row">
        <span className="crop-tile-price tabular-nums">
          <PriceValue value={summary.bestModal} lang={lang} />
        </span>
        {perKg && (
          <span className="crop-tile-kg tabular-nums">
            {t("cropTile.perKg", { price: perKg.replace(/^₹/, "") })}
          </span>
        )}
      </div>
      <span className="crop-tile-market" title={fullMarketLabel}>
        {t("cropTile.bestAt", { market: compactMarket })}
      </span>
    </button>
  );
}
