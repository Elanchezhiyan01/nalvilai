import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useData } from "./DataContext.jsx";
import { LAST_CROP_STORAGE_KEY } from "../config/defaults.js";

const CropSelectionContext = createContext(null);

function pickDefaultCrop(commodities) {
  if (!Array.isArray(commodities) || commodities.length === 0) return "";
  try {
    const saved = window.localStorage.getItem(LAST_CROP_STORAGE_KEY);
    if (saved && commodities.some((item) => item.commodity === saved)) {
      return saved;
    }
  } catch {
    // Ignore storage errors
  }
  const byCount = [...commodities].sort(
    (a, b) => Number(b.observation_count ?? 0) - Number(a.observation_count ?? 0)
  );
  return byCount[0]?.commodity || "";
}

export function CropSelectionProvider({ children }) {
  const { data } = useData();
  const commodities = data?.commodities;
  const [selectedCrop, setSelectedCropState] = useState(() =>
    pickDefaultCrop(commodities)
  );

  useEffect(() => {
    if (!Array.isArray(commodities) || commodities.length === 0) return;
    setSelectedCropState((prev) => {
      if (prev && commodities.some((item) => item.commodity === prev)) {
        return prev;
      }
      return pickDefaultCrop(commodities);
    });
  }, [commodities]);

  const setSelectedCrop = useCallback((crop) => {
    if (!crop) return;
    setSelectedCropState(crop);
    try {
      window.localStorage.setItem(LAST_CROP_STORAGE_KEY, crop);
    } catch {
      // Ignore storage errors
    }
  }, []);

  const value = useMemo(
    () => ({ selectedCrop, setSelectedCrop }),
    [selectedCrop, setSelectedCrop]
  );

  return (
    <CropSelectionContext.Provider value={value}>
      {children}
    </CropSelectionContext.Provider>
  );
}

export function useSelectedCrop() {
  const ctx = useContext(CropSelectionContext);
  if (!ctx) {
    throw new Error("useSelectedCrop must be used within a CropSelectionProvider");
  }
  return ctx;
}
