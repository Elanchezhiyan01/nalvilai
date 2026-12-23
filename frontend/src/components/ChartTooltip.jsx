import { useTranslation } from "react-i18next";
import { formatPricePerQuintal } from "../utils/format.js";

/**
 * Shared Recharts tooltip for monetary series across farmer and analyst charts.
 */
export function ChartTooltip({
  active,
  payload,
  label,
  formatter,
}) {
  const { i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const formatVal = formatter || ((v) => formatPricePerQuintal(v, lang));
  if (!active || !payload || payload.length === 0) return null;

  return (
    <div className="chart-tooltip">
      <p className="chart-tooltip-title">{label}</p>
      {payload.map((entry) => (
        <div key={entry.dataKey ?? entry.name} className="chart-tooltip-row">
          <span>{entry.name}:</span>
          <strong className="tabular-nums">{formatVal(entry.value)}</strong>
        </div>
      ))}
    </div>
  );
}
