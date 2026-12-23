import { useMemo } from "react";
import { useData } from "../context/DataContext.jsx";
import { buildHeroData } from "../utils/heroData.js";

export function useHeroData(selectedCrop, lang = "ta") {
  const { data } = useData();
  const rows = data?.rows;
  const commodities = data?.commodities;

  return useMemo(
    () => buildHeroData(rows, commodities, selectedCrop, lang),
    [rows, commodities, selectedCrop, lang]
  );
}
