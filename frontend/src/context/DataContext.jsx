import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { loadData } from "../data/loadData.js";

const DataContext = createContext(null);

export function DataProvider({ children }) {
  const [data, setData] = useState(null);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState(null);
  const [attempt, setAttempt] = useState(0);

  const retry = useCallback(() => {
    setAttempt((prev) => prev + 1);
  }, []);

  useEffect(() => {
    let active = true;

    setStatus("loading");
    setError(null);

    loadData()
      .then((loaded) => {
        if (!active) return;
        setData(loaded);
        setStatus("ready");
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err : new Error("Failed to load data"));
        setStatus("error");
      });

    return () => {
      active = false;
    };
  }, [attempt]);

  const value = useMemo(
    () => ({
      data,
      status,
      error,
      retry,
    }),
    [data, status, error, retry]
  );

  return <DataContext.Provider value={value}>{children}</DataContext.Provider>;
}

export function useData() {
  const ctx = useContext(DataContext);
  if (!ctx) {
    throw new Error("useData must be used inside a DataProvider");
  }
  return ctx;
}
