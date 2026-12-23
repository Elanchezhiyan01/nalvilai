import namesTa from "./names.ta.json" with { type: "json" };

/**
 * Resolve a localized display name from names.ta.json when lang === "ta".
 * Falls back cleanly to the original English value if no Tamil mapping exists,
 * or to unspecifiedLabel when the value is null/empty.
 */
export function getLocalizedName(
  category,
  englishValue,
  lang = "ta",
  unspecifiedLabel = "Unspecified",
  options = {}
) {
  if (
    englishValue === null ||
    englishValue === undefined ||
    englishValue === ""
  ) {
    return unspecifiedLabel;
  }

  const raw = String(englishValue);
  if (lang === "ta") {
    if (options?.short) {
      const shortMapped = namesTa?.[`${category}Short`]?.[raw];
      if (typeof shortMapped === "string" && shortMapped.trim().length > 0) {
        return shortMapped;
      }
    }
    const mapped = namesTa?.[category]?.[raw];
    if (typeof mapped === "string" && mapped.trim().length > 0) {
      return mapped;
    }
  }

  return raw;
}

/**
 * Trim repetitive wholesale market suffixes on narrow mobile cards while keeping
 * the full official name available on tap or in popups.
 */
export function getCompactMarketName(localizedName) {
  const raw = String(localizedName ?? "").trim();
  if (!raw) return "";
  return raw
    .replace(/\s*\(\s*(?:Uzhavar Sandhai|Wholesale Market|APMC|உழவர் சந்தை|மொத்த விற்பனை சந்தை)\s*\)\s*$/iu, "")
    .replace(/\s*(மொத்த விற்பனை சந்தை|உழவர் சந்தை)$/u, "")
    .replace(/\s*(Wholesale Market|Uzhavar Sandhai)$/i, "")
    .trim() || raw;
}

/**
 * Match a search query against both English and Tamil mapped names.
 */
export function matchesBilingualQuery(englishValue, category, query) {
  const normalized = String(query ?? "").trim().toLowerCase();
  if (!normalized) {
    return true;
  }

  const raw = String(englishValue ?? "").toLowerCase();
  if (raw.includes(normalized)) {
    return true;
  }

  const taName = String(namesTa?.[category]?.[englishValue] ?? "").toLowerCase();
  return taName.includes(normalized);
}
