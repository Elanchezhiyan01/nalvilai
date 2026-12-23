import { formatINR, getQuintalUnit } from "../utils/format.js";

/**
 * Renders an INR price with a small, non-clipping "/ Quintal" or "/ குவிண்டால்" unit label.
 * Keeps the original AGMARKNET price value unchanged.
 */
export function PriceValue({ value, lang = "ta", className = "" }) {
  const formatted = formatINR(value);
  if (formatted === "—") {
    return <span className={`tabular-nums ${className}`.trim()}>—</span>;
  }

  return (
    <span className={`price-per-qtl tabular-nums ${className}`.trim()}>
      <span>{formatted}</span>
      <span className="price-unit-sm"> / {getQuintalUnit(lang)}</span>
    </span>
  );
}
