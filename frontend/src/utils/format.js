const FORTY_EIGHT_HOURS_MS = 48 * 60 * 60 * 1000;

/**
 * Format numeric value as Indian Rupees (INR).
 * Null, undefined, or non-finite values display as "—", never as zero.
 */
export function formatINR(value) {
  if (value === null || value === undefined || typeof value === "boolean") {
    return "—";
  }
  const numeric = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(numeric) || value === "") {
    return "—";
  }

  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: Number.isInteger(numeric) ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(numeric);
}

/**
 * Return the localized full unit name for Quintal (100 kg).
 * Never returns abbreviated forms such as "/குவி" or "/qtl".
 */
export function getQuintalUnit(lang = "ta") {
  return lang === "en" ? "Quintal" : "குவிண்டால்";
}

/**
 * Format numeric price in INR per Quintal (100 kg) without converting the value.
 * English: "₹1,900 / Quintal"
 * Tamil:   "₹1,900 / குவிண்டால்"
 * Null, undefined, or non-finite values display as "—".
 */
export function formatPricePerQuintal(value, lang = "ta") {
  const formatted = formatINR(value);
  if (formatted === "—") {
    return "—";
  }
  return `${formatted} / ${getQuintalUnit(lang)}`;
}

/**
 * Format numeric value using locale grouping.
 * Returns "—" for null, undefined, or non-finite values.
 */
export function formatNumber(value, lang = "en", options = {}) {
  if (value === null || value === undefined || typeof value === "boolean") {
    return "—";
  }
  const numeric = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(numeric) || value === "") {
    return "—";
  }

  const locale = lang === "ta" ? "ta-IN" : "en-IN";
  return new Intl.NumberFormat(locale, options).format(numeric);
}

/**
 * Format YYYY-MM-DD arrival date for display without timezone drift.
 */
export function formatDateDisplay(dateStr, lang = "ta") {
  if (!dateStr || typeof dateStr !== "string") {
    return "—";
  }
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateStr.trim());
  if (!match) {
    return dateStr;
  }

  const utcDate = new Date(
    Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
  );
  if (Number.isNaN(utcDate.getTime())) {
    return dateStr;
  }

  const locale = lang === "ta" ? "ta-IN" : "en-IN";
  return new Intl.DateTimeFormat(locale, {
    year: "numeric",
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  }).format(utcDate);
}

/**
 * Format YYYY-MM-DD arrival date concisely without the year for compact mobile badges.
 */
export function formatShortDateDisplay(dateStr, lang = "ta") {
  if (!dateStr || typeof dateStr !== "string") {
    return "—";
  }
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateStr.trim());
  if (!match) {
    return dateStr;
  }

  const utcDate = new Date(
    Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
  );
  if (Number.isNaN(utcDate.getTime())) {
    return dateStr;
  }

  const locale = lang === "ta" ? "ta-IN" : "en-IN";
  return new Intl.DateTimeFormat(locale, {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  }).format(utcDate);
}

/**
 * Format an ISO-8601 UTC timestamp in India Standard Time (Asia/Kolkata).
 */
export function formatUtcTimestamp(isoStr, lang = "ta") {
  if (!isoStr || typeof isoStr !== "string") {
    return "—";
  }
  const parsed = new Date(isoStr);
  if (Number.isNaN(parsed.getTime())) {
    return "—";
  }

  const locale = lang === "ta" ? "ta-IN" : "en-IN";
  const formatted = new Intl.DateTimeFormat(locale, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Asia/Kolkata",
  }).format(parsed);

  return `${formatted} IST`;
}

/**
 * Determine if max_arrival_date is more than 48 hours older than the current
 * date/time in India (Asia/Kolkata).
 */
export function isSnapshotStale(maxArrivalDate, nowDate = new Date()) {
  if (!maxArrivalDate || typeof maxArrivalDate !== "string") {
    return false;
  }
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(maxArrivalDate.trim());
  if (!match) {
    return false;
  }

  const arrivalStartIstMs = Date.parse(`${maxArrivalDate.trim()}T00:00:00+05:30`);
  const nowMs =
    nowDate instanceof Date ? nowDate.getTime() : new Date(nowDate).getTime();

  if (!Number.isFinite(arrivalStartIstMs) || !Number.isFinite(nowMs)) {
    return false;
  }

  return nowMs - arrivalStartIstMs > FORTY_EIGHT_HOURS_MS;
}

/**
 * Detect whether the loaded dataset metadata identifies sample/development fixture data.
 */
export function isSampleFixture(metadata) {
  const batchId = String(metadata?.source_batch_id ?? "").toLowerCase();
  if (!batchId) return false;
  return (
    batchId.startsWith("sample_") ||
    batchId.includes("sample") ||
    batchId.includes("fixture")
  );
}
