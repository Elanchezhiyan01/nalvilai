import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { MonitorIcon, SmartphoneIcon } from "./Icons.jsx";

const STORAGE_KEY = "tn_crop_mobile_preview";

function readInitialPreview() {
  if (typeof window === "undefined") return false;
  try {
    return window.sessionStorage.getItem(STORAGE_KEY) === "mobile";
  } catch {
    return false;
  }
}

/**
 * Temporary dev layout preview toggle to switch between desktop and mobile layouts.
 */
export function ViewportToggle() {
  const { t } = useTranslation();
  const [isMobilePreview, setIsMobilePreview] = useState(readInitialPreview);

  useEffect(() => {
    if (typeof document === "undefined") return;
    if (isMobilePreview) {
      document.documentElement.setAttribute("data-viewport", "mobile");
    } else {
      document.documentElement.removeAttribute("data-viewport");
    }
    try {
      if (isMobilePreview) {
        window.sessionStorage.setItem(STORAGE_KEY, "mobile");
      } else {
        window.sessionStorage.removeItem(STORAGE_KEY);
      }
    } catch {
      // Ignore storage errors in restricted browsing modes
    }
  }, [isMobilePreview]);

  const label = isMobilePreview
    ? t("app.mobilePreviewDisable")
    : t("app.mobilePreviewEnable");

  return (
    <button
      type="button"
      className={`viewport-toggle-btn ${isMobilePreview ? "is-active" : ""}`}
      aria-pressed={isMobilePreview}
      aria-label={label}
      title={label}
      onClick={() => setIsMobilePreview((prev) => !prev)}
    >
      {isMobilePreview ? <MonitorIcon size={16} /> : <SmartphoneIcon size={16} />}
      <span className="viewport-toggle-text">
        {isMobilePreview
          ? t("app.desktopPreviewShort")
          : t("app.mobilePreviewShort")}
      </span>
    </button>
  );
}
