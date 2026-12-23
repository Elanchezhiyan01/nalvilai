import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import ta from "./ta.json" with { type: "json" };
import en from "./en.json" with { type: "json" };

export const LANG_STORAGE_KEY = "tn_crop_lang";
export const SUPPORTED_LANGS = ["ta", "en"];

export function getSavedLanguage() {
  if (typeof window === "undefined") {
    return "ta";
  }
  try {
    const saved = window.localStorage.getItem(LANG_STORAGE_KEY);
    return SUPPORTED_LANGS.includes(saved) ? saved : "ta";
  } catch {
    return "ta";
  }
}

function syncDocumentLang(lang) {
  if (typeof document !== "undefined" && document.documentElement) {
    document.documentElement.lang = lang;
  }
}

const initialLanguage = getSavedLanguage();

i18n.use(initReactI18next).init({
  resources: {
    ta: { translation: ta },
    en: { translation: en },
  },
  lng: initialLanguage,
  fallbackLng: "en",
  interpolation: {
    escapeValue: false,
  },
});

syncDocumentLang(initialLanguage);

i18n.on("languageChanged", (lng) => {
  const normalized = SUPPORTED_LANGS.includes(lng) ? lng : "ta";
  syncDocumentLang(normalized);
});

export function setAppLanguage(lang) {
  const nextLang = SUPPORTED_LANGS.includes(lang) ? lang : "ta";
  if (typeof window !== "undefined") {
    try {
      window.localStorage.setItem(LANG_STORAGE_KEY, nextLang);
    } catch {
      // Ignore storage errors in restricted browsing modes
    }
  }
  syncDocumentLang(nextLang);
  return i18n.changeLanguage(nextLang);
}

export default i18n;
