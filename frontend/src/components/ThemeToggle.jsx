import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Moon, Sun } from "lucide-react";

const STORAGE_KEY = "tn_crop_theme";

function readInitialTheme() {
  if (typeof window === "undefined") return false;
  try {
    return window.localStorage.getItem(STORAGE_KEY) === "dark";
  } catch {
    return false;
  }
}

export function ThemeToggle() {
  const { t } = useTranslation();
  const [isDark, setIsDark] = useState(readInitialTheme);

  useEffect(() => {
    if (typeof document === "undefined") return;
    document.documentElement.classList.toggle("dark", isDark);
    try {
      window.localStorage.setItem(STORAGE_KEY, isDark ? "dark" : "light");
    } catch {
      // Ignore storage errors in restricted browsing modes
    }
  }, [isDark]);

  const label = isDark ? t("app.themeLight") : t("app.themeDark");

  return (
    <button
      type="button"
      className="theme-toggle-btn"
      aria-pressed={isDark}
      aria-label={label}
      title={label}
      onClick={() => setIsDark((prev) => !prev)}
    >
      {isDark ? <Sun size={16} /> : <Moon size={16} />}
    </button>
  );
}
