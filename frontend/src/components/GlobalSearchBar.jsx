import { useEffect, useId, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { MapPin, Search, Sprout, Store, X } from "lucide-react";
import { useData } from "../context/DataContext.jsx";
import { useSelectedCrop } from "../context/CropSelectionContext.jsx";
import {
  getCompactMarketName,
  getLocalizedName,
  matchesBilingualQuery,
} from "../i18n/localize.js";

const MAX_PER_GROUP = 4;

export function GlobalSearchBar() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const { data } = useData();
  const { setSelectedCrop } = useSelectedCrop();
  const navigate = useNavigate();
  const location = useLocation();
  const inputId = useId();
  const listboxId = useId();
  const rootRef = useRef(null);

  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);

  useEffect(() => {
    const onPointerDown = (event) => {
      if (rootRef.current && !rootRef.current.contains(event.target)) {
        setOpen(false);
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, []);

  const suggestions = useMemo(() => {
    const trimmed = query.trim();
    if (!trimmed || !data) {
      return { crops: [], districts: [], markets: [], flat: [] };
    }

    const crops = (data.commodities || [])
      .filter((item) =>
        matchesBilingualQuery(item.commodity, "commodities", trimmed)
      )
      .slice(0, MAX_PER_GROUP)
      .map((item) => ({
        type: "crop",
        id: `crop:${item.commodity}`,
        value: item.commodity,
        label: getLocalizedName("commodities", item.commodity, lang),
        sub:
          lang === "ta"
            ? item.commodity
            : getLocalizedName("commodities", item.commodity, "ta"),
      }));

    const districts = (data.districts || [])
      .filter((d) => matchesBilingualQuery(d, "districts", trimmed))
      .slice(0, MAX_PER_GROUP)
      .map((d) => ({
        type: "district",
        id: `district:${d}`,
        value: d,
        label: getLocalizedName("districts", d, lang),
        sub: lang === "ta" ? d : getLocalizedName("districts", d, "ta"),
      }));

    const markets = (data.markets || [])
      .filter((m) => matchesBilingualQuery(m.market_name, "markets", trimmed))
      .slice(0, MAX_PER_GROUP)
      .map((m) => {
        const fullLabel = getLocalizedName("markets", m.market_name, lang);
        return {
          type: "market",
          id: `market:${m.market_id}`,
          value: m.market_id,
          label: getCompactMarketName(fullLabel),
          sub: getLocalizedName("districts", m.district, lang),
        };
      });

    return {
      crops,
      districts,
      markets,
      flat: [...crops, ...districts, ...markets],
    };
  }, [data, lang, query]);

  const handleSelect = (item) => {
    setQuery("");
    setOpen(false);
    setActiveIndex(-1);

    if (item.type === "crop") {
      setSelectedCrop(item.value);
      if (location.pathname !== "/") {
        navigate("/prices", { state: { commodity: item.value } });
      }
      return;
    }

    if (item.type === "district") {
      navigate("/prices", { state: { district: item.value } });
      return;
    }

    if (item.type === "market") {
      navigate("/prices", { state: { marketId: item.value } });
    }
  };

  const handleKeyDown = (event) => {
    const total = suggestions.flat.length;
    if (event.key === "Escape") {
      setOpen(false);
      setActiveIndex(-1);
      return;
    }
    if (!open || total === 0) return;

    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((prev) => (prev + 1) % total);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((prev) => (prev <= 0 ? total - 1 : prev - 1));
    } else if (event.key === "Enter" && activeIndex >= 0) {
      event.preventDefault();
      handleSelect(suggestions.flat[activeIndex]);
    }
  };

  const showDropdown = open && query.trim().length > 0;
  let runningIdx = -1;

  const renderGroup = (title, items, Icon) => {
    if (!items.length) return null;
    return (
      <div className="global-search-group" key={title}>
        <div className="global-search-group-label">{title}</div>
        {items.map((item) => {
          runningIdx += 1;
          const isActive = runningIdx === activeIndex;
          return (
            <button
              key={item.id}
              type="button"
              role="option"
              aria-selected={isActive}
              className={`global-search-option${isActive ? " is-active" : ""}`}
              onClick={() => handleSelect(item)}
            >
              <span className="global-search-opt-icon" aria-hidden="true">
                <Icon size={15} />
              </span>
              <span className="global-search-opt-body">
                <span className="global-search-opt-label">{item.label}</span>
                {item.sub && item.sub !== item.label ? (
                  <span className="global-search-opt-sub">{item.sub}</span>
                ) : null}
              </span>
            </button>
          );
        })}
      </div>
    );
  };

  return (
    <div className="global-search-wrap" ref={rootRef}>
      <div className="global-search-field">
        <Search
          size={16}
          className="global-search-icon"
          aria-hidden="true"
        />
        <label htmlFor={inputId} className="sr-only">
          {t("globalSearch.ariaLabel")}
        </label>
        <input
          id={inputId}
          type="search"
          role="combobox"
          aria-expanded={showDropdown}
          aria-controls={listboxId}
          aria-autocomplete="list"
          autoComplete="off"
          className="global-search-input"
          placeholder={t("globalSearch.placeholder")}
          value={query}
          onFocus={() => setOpen(true)}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
            setActiveIndex(-1);
          }}
          onKeyDown={handleKeyDown}
        />
        {query ? (
          <button
            type="button"
            className="global-search-clear"
            aria-label={t("globalSearch.clear")}
            onClick={() => {
              setQuery("");
              setActiveIndex(-1);
              setOpen(false);
            }}
          >
            <X size={15} aria-hidden="true" />
          </button>
        ) : null}
      </div>

      {showDropdown ? (
        <div
          id={listboxId}
          role="listbox"
          className="global-search-dropdown"
        >
          {suggestions.flat.length === 0 ? (
            <div className="global-search-empty">
              {t("globalSearch.noMatches")}
            </div>
          ) : (
            <>
              {renderGroup(
                t("globalSearch.groupCrops"),
                suggestions.crops,
                Sprout
              )}
              {renderGroup(
                t("globalSearch.groupDistricts"),
                suggestions.districts,
                MapPin
              )}
              {renderGroup(
                t("globalSearch.groupMarkets"),
                suggestions.markets,
                Store
              )}
            </>
          )}
        </div>
      ) : null}
    </div>
  );
}
