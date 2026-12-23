import { useTranslation } from "react-i18next";
import { useLocation, useNavigate } from "react-router-dom";
import { BarChart3, Sprout } from "lucide-react";

export function ModeToggle({ fullWidth = false, onNavigate }) {
  const { t } = useTranslation();
  const location = useLocation();
  const navigate = useNavigate();

  const isAnalyst = location.pathname.startsWith("/analyst");

  function switchMode(targetIsAnalyst) {
    if (targetIsAnalyst && !isAnalyst) {
      navigate("/analyst");
      if (onNavigate) onNavigate();
    } else if (!targetIsAnalyst && isAnalyst) {
      navigate("/");
      if (onNavigate) onNavigate();
    }
  }

  return (
    <div
      className={`mode-switch${fullWidth ? " mode-switch--full" : ""}${isAnalyst ? " is-analyst" : ""}`}
      role="group"
      aria-label={t("app.modeSwitchLabel")}
    >
      <span className="mode-switch-thumb" aria-hidden="true" />
      <button
        type="button"
        className={`mode-switch-btn${!isAnalyst ? " is-active" : ""}`}
        aria-pressed={!isAnalyst}
        onClick={() => switchMode(false)}
      >
        <Sprout size={14} aria-hidden="true" />
        <span>{t("app.farmerMode")}</span>
      </button>
      <button
        type="button"
        className={`mode-switch-btn${isAnalyst ? " is-active" : ""}`}
        aria-pressed={isAnalyst}
        onClick={() => switchMode(true)}
      >
        <BarChart3 size={14} aria-hidden="true" />
        <span>{t("app.analystMode")}</span>
      </button>
    </div>
  );
}
