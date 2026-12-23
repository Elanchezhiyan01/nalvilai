import { useId, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Check, ChevronRight, Search, Share2, Star, X } from "lucide-react";
import { useData } from "../context/DataContext.jsx";
import { useHeroData } from "../hooks/useHeroData.js";
import {
  getCompactMarketName,
  getLocalizedName,
  matchesBilingualQuery,
} from "../i18n/localize.js";
import {
  formatDateDisplay,
  formatINR,
  formatPricePerQuintal,
  getQuintalUnit,
} from "../utils/format.js";
import { formatKgRate } from "../utils/heroData.js";
import { PriceTag } from "./PriceTag.jsx";
import { CropCrate } from "./CropCrate.jsx";

const PINNED_STORAGE_KEY = "tn_pinned_crops";

function readPinnedCrops() {
  try {
    const raw = window.localStorage.getItem(PINNED_STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((c) => typeof c === "string") : [];
  } catch {
    return [];
  }
}

export function HeroPriceSection({ selectedCrop, onSelectCrop }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const headingId = useId();
  const searchInputId = useId();
  const { data } = useData();
  const hero = useHeroData(selectedCrop, lang);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [pickerQuery, setPickerQuery] = useState("");
  const [pinnedCrops, setPinnedCrops] = useState(() => readPinnedCrops());
  const [selectedQtyKg, setSelectedQtyKg] = useState(100);
  const [copied, setCopied] = useState(false);

  const handleShare = async () => {
    const cropName = lang === "en" ? hero.cropNameEn : hero.cropNameTa;
    const text = t("hero.shareText", {
      crop: cropName,
      priceKg: hero.pricePerKgText,
      priceQuintal: formatPricePerQuintal(hero.pricePerQuintal, lang),
      market: hero.bestMarketShort,
      date: formattedDate,
    });
    if (typeof navigator !== "undefined" && navigator.share) {
      try {
        await navigator.share({ text });
        return;
      } catch {
        // Fallback to clipboard/WhatsApp below if user cancels or unsupported
      }
    }
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, "_blank", "noopener,noreferrer");
    }
  };

  const qtyPayout =
    Number.isFinite(Number(hero.pricePerQuintal)) && Number(hero.pricePerQuintal) > 0
      ? (Number(hero.pricePerQuintal) * selectedQtyKg) / 100
      : null;

  const togglePin = (commodity) => {
    setPinnedCrops((prev) => {
      const next = prev.includes(commodity)
        ? prev.filter((c) => c !== commodity)
        : [commodity, ...prev];
      try {
        window.localStorage.setItem(PINNED_STORAGE_KEY, JSON.stringify(next));
      } catch {
        // Ignore storage errors in private browsing
      }
      return next;
    });
  };

  const topFiveMarkets = useMemo(
    () => hero.marketRows.slice(0, 5),
    [hero.marketRows]
  );

  const maxMarketPrice = useMemo(() => {
    const val = Number(topFiveMarkets[0]?.modal_price ?? 0);
    return Number.isFinite(val) && val > 0 ? val : 1;
  }, [topFiveMarkets]);

  const topFiveSpread = useMemo(() => {
    const prices = topFiveMarkets
      .map((row) => Number(row.modal_price))
      .filter((n) => Number.isFinite(n));
    if (prices.length < 2) return null;
    const diff = Math.max(...prices) - Math.min(...prices);
    return diff > 0 ? diff : null;
  }, [topFiveMarkets]);

  const quintalUnit = getQuintalUnit(lang);

  const orderedChips = useMemo(() => {
    const pinnedSet = new Set(pinnedCrops);
    return [...hero.otherCrops].sort((a, b) => {
      const aPin = pinnedSet.has(a.commodity) ? 0 : 1;
      const bPin = pinnedSet.has(b.commodity) ? 0 : 1;
      return aPin - bPin;
    });
  }, [hero.otherCrops, pinnedCrops]);

  const priceRange = useMemo(() => {
    const prices = hero.marketRows
      .map((row) => Number(row.modal_price))
      .filter((n) => Number.isFinite(n));
    if (prices.length < 2) return null;
    const min = Math.min(...prices);
    const max = Math.max(...prices);
    if (max <= min) return null;
    const avg = Math.round(prices.reduce((sum, n) => sum + n, 0) / prices.length);
    const avgPct = Math.min(92, Math.max(8, Math.round(((avg - min) / (max - min)) * 100)));
    return { min, avg, max, avgPct };
  }, [hero.marketRows]);

  const pickerCrops = useMemo(() => {
    const list = Array.isArray(data?.commodities) ? data.commodities : [];
    const sorted = [...list].sort(
      (a, b) => Number(b.observation_count ?? 0) - Number(a.observation_count ?? 0)
    );
    return sorted.filter((item) =>
      matchesBilingualQuery(item.commodity, "commodities", pickerQuery)
    );
  }, [data?.commodities, pickerQuery]);

  const formattedDate = hero.latestDate
    ? formatDateDisplay(hero.latestDate, lang)
    : "—";

  return (
    <section className="hero-market-section" aria-labelledby={headingId}>
      <div className="hero-grid">
        <div className="hero-visual-col">
          <p className="hero-eyebrow">
            {t("hero.eyebrowDate", { date: formattedDate })}
          </p>

          <PriceTag
            cropKey={hero.cropKey}
            cropNameTa={hero.cropNameTa}
            cropNameEn={hero.cropNameEn}
            latestDate={hero.latestDate}
            bestMarketShort={hero.bestMarketShort}
            pricePerKgText={hero.pricePerKgText}
            pricePerQuintal={hero.pricePerQuintal}
            swingKey={`${hero.cropKey}-${hero.latestDate}`}
            headingId={headingId}
          />

          <CropCrate
            cropKey={hero.cropKey}
            bestMarketShort={hero.bestMarketShort}
          />

          <div
            className="hero-chip-row"
            role="group"
            aria-label={t("hero.cropChipsLabel")}
          >
            {orderedChips.map((crop) => {
              const label = lang === "en" ? crop.cropNameEn : crop.cropNameTa;
              const isSelected = crop.commodity === hero.cropKey;
              const isPinned = pinnedCrops.includes(crop.commodity);
              return (
                <div
                  key={crop.commodity}
                  className={`hero-chip-shell${isSelected ? " is-selected" : ""}`}
                >
                  <button
                    type="button"
                    className={`hero-crop-chip${isSelected ? " is-selected" : ""}`}
                    aria-pressed={isSelected}
                    onClick={() => onSelectCrop(crop.commodity)}
                  >
                    <span className="hero-chip-top">
                      <span
                        className="hero-chip-dot"
                        style={{ backgroundColor: crop.color }}
                        aria-hidden="true"
                      />
                      <span className="hero-chip-name">{label}</span>
                    </span>
                    <span className="hero-chip-price tabular-nums">
                      {crop.pricePerKgText === "—"
                        ? "—"
                        : `₹${crop.pricePerKgText} ${t("hero.perKgUnitShort")}`}
                    </span>
                  </button>
                  <button
                    type="button"
                    className={`hero-chip-pin${isPinned ? " is-pinned" : ""}`}
                    aria-pressed={isPinned}
                    aria-label={t(isPinned ? "hero.unpinCrop" : "hero.pinCrop", {
                      crop: label,
                    })}
                    onClick={() => togglePin(crop.commodity)}
                  >
                    <Star
                      size={13}
                      fill={isPinned ? "currentColor" : "none"}
                      aria-hidden="true"
                    />
                  </button>
                </div>
              );
            })}

            <button
              type="button"
              className="hero-crop-chip hero-crop-chip--more"
              onClick={() => setPickerOpen(true)}
            >
              <span>{t("hero.moreCropsShort")}</span>
              <ChevronRight size={16} aria-hidden="true" />
            </button>
          </div>
        </div>

        <div className="hero-bars-panel">
          <div className="hero-bars-head">
            <div>
              <h2 className="section-title">
                {t("hero.topMarketsHeading", {
                  crop: lang === "en" ? hero.cropNameEn : hero.cropNameTa,
                })}
              </h2>
              <p className="hero-bars-caption">{t("hero.barsScaleCaption")}</p>
            </div>
            <div className="hero-bars-head-actions">
              {topFiveSpread !== null ? (
                <span className="hero-spread-pill tabular-nums">
                  {t("farmer.dashboard.priceSpreadTitleShort")}: {formatINR(topFiveSpread)} / {quintalUnit}
                </span>
              ) : null}
              <button
                type="button"
                className={`hero-share-btn${copied ? " is-copied" : ""}`}
                onClick={handleShare}
              >
                {copied ? (
                  <Check size={14} aria-hidden="true" />
                ) : (
                  <Share2 size={14} aria-hidden="true" />
                )}
                <span>{t(copied ? "hero.shareCopied" : "hero.sharePrice")}</span>
              </button>
            </div>
          </div>

          <ol className="hero-market-bars">
            {topFiveMarkets.map((row, index) => {
              const fullMarket = getLocalizedName("markets", row.market_name, lang);
              const marketShort = getCompactMarketName(fullMarket);
              const price = Number(row.modal_price);
              const kgText = formatKgRate(row.modal_price);
              const widthPct = Number.isFinite(price)
                ? Math.max(8, Math.round((price / maxMarketPrice) * 100))
                : 0;
              const isBest = index === 0;

              return (
                <li
                  key={row.price_id}
                  className={`hero-bar-item${isBest ? " is-best" : ""}`}
                >
                  <div className="hero-bar-label-row">
                    <span className="hero-bar-identity">
                      <span
                        className={`hero-bar-rank tabular-nums${isBest ? " is-best" : ""}`}
                        aria-hidden="true"
                      >
                        {index + 1}
                      </span>
                      <span className="hero-bar-market" title={fullMarket}>
                        {marketShort}
                      </span>
                    </span>
                    <span className="hero-bar-price-group">
                      <span className="hero-bar-price tabular-nums">
                        {formatINR(row.modal_price)}
                      </span>
                      {kgText !== "—" ? (
                        <span className="hero-bar-kg tabular-nums">
                          ₹{kgText} {t("hero.perKgUnitShort")}
                        </span>
                      ) : null}
                    </span>
                  </div>
                  <div className="hero-bar-track" aria-hidden="true">
                    <div
                      className={`hero-bar-fill${isBest ? " is-best" : ""}`}
                      style={{ width: `${widthPct}%` }}
                    />
                  </div>
                </li>
              );
            })}
          </ol>

          {qtyPayout !== null ? (
            <div className="hero-qty-preview">
              <span className="hero-qty-label">{t("hero.qtyPreviewLabel")}</span>
              <div className="hero-qty-pills" role="group" aria-label={t("hero.qtyPreviewLabel")}>
                {[
                  { kg: 10, key: "hero.qty10kg" },
                  { kg: 100, key: "hero.qty100kg" },
                  { kg: 1000, key: "hero.qty1ton" },
                ].map((opt) => (
                  <button
                    key={opt.kg}
                    type="button"
                    aria-pressed={selectedQtyKg === opt.kg}
                    className={`hero-qty-pill${selectedQtyKg === opt.kg ? " is-active" : ""}`}
                    onClick={() => setSelectedQtyKg(opt.kg)}
                  >
                    {t(opt.key)}
                  </button>
                ))}
              </div>
              <strong className="hero-qty-amount tabular-nums">
                {formatINR(qtyPayout)}
              </strong>
              {selectedQtyKg >= 50 ? (
                <span className="hero-qty-sacks tabular-nums">
                  {t("hero.qtySacksApprox", {
                    count: Math.round(selectedQtyKg / 50),
                  })}
                </span>
              ) : null}
            </div>
          ) : null}

          <Link
            to="/prices"
            state={{ commodity: hero.cropKey }}
            className="btn btn-outline hero-all-prices-btn"
          >
            <span>{t("hero.allPricesBtn")}</span>
            <ChevronRight size={16} aria-hidden="true" />
          </Link>
        </div>
      </div>

      {priceRange ? (
        <div
          className="hero-price-ruler"
          aria-label={`${t("hero.rangeLow")} ${formatINR(priceRange.min)}, ${t("hero.rangeAvg")} ${formatINR(priceRange.avg)}, ${t("hero.rangeHigh")} ${formatINR(priceRange.max)}`}
        >
          <div className="hero-ruler-track" aria-hidden="true">
            <span className="hero-ruler-dot hero-ruler-dot--low" />
            <span
              className="hero-ruler-dot hero-ruler-dot--avg"
              style={{ left: `${priceRange.avgPct}%` }}
            />
            <span className="hero-ruler-dot hero-ruler-dot--high" />
          </div>
          <div className="hero-ruler-labels tabular-nums">
            <span className="hero-ruler-item">
              <span className="hero-ruler-tag">{t("hero.rangeLow")}</span>{" "}
              <strong>{formatINR(priceRange.min)}</strong>
            </span>
            <span className="hero-ruler-item hero-ruler-item--avg">
              <span className="hero-ruler-tag">{t("hero.rangeAvg")}</span>{" "}
              <strong>{formatINR(priceRange.avg)}</strong>
            </span>
            <span className="hero-ruler-item hero-ruler-item--high">
              <span className="hero-ruler-tag">{t("hero.rangeHigh")}</span>{" "}
              <strong>{formatINR(priceRange.max)}</strong>
            </span>
          </div>
        </div>
      ) : null}

      {pickerOpen ? (
        <div
          className="filter-sheet-backdrop"
          role="presentation"
          onClick={() => setPickerOpen(false)}
        >
          <div
            className="filter-sheet"
            role="dialog"
            aria-modal="true"
            aria-label={t("hero.pickerTitle")}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="filter-sheet-handle" aria-hidden="true" />
            <div className="filter-sheet-header">
              <h2 className="section-title">{t("hero.pickerTitle")}</h2>
              <button
                type="button"
                className="icon-btn filter-sheet-close"
                onClick={() => setPickerOpen(false)}
                aria-label={t("app.closeMenu")}
              >
                <X size={20} aria-hidden="true" />
              </button>
            </div>

            <div className="hero-picker-search">
              <label htmlFor={searchInputId} className="sr-only">
                {t("hero.pickerSearchLabel")}
              </label>
              <Search size={16} aria-hidden="true" className="hero-picker-search-icon" />
              <input
                id={searchInputId}
                type="search"
                className="input hero-picker-input"
                placeholder={t("hero.pickerSearchPlaceholder")}
                value={pickerQuery}
                onChange={(e) => setPickerQuery(e.target.value)}
                autoFocus
              />
            </div>

            <div className="hero-picker-list">
              {pickerCrops.map((item) => {
                const isSelected = item.commodity === hero.cropKey;
                const name = getLocalizedName("commodities", item.commodity, lang);
                return (
                  <button
                    key={item.commodity}
                    type="button"
                    className={`hero-picker-item${isSelected ? " is-selected" : ""}`}
                    aria-pressed={isSelected}
                    onClick={() => {
                      onSelectCrop(item.commodity);
                      setPickerOpen(false);
                      setPickerQuery("");
                    }}
                  >
                    <span>{name}</span>
                    {lang === "ta" && name !== item.commodity ? (
                      <span className="hero-picker-sub">{item.commodity}</span>
                    ) : null}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
