"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

export type Apiary = { id: number; name: string; region: string; lat: number; lon: number };
type ApiaryContextValue = { apiaries: Apiary[]; selectedId: number | null; selectedApiary: Apiary | null; loading: boolean; error: string; refresh: () => Promise<void>; select: (id: number) => void };
const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const STORAGE_KEY = "digital-hive-selected-apiary";
const LOCAL_DEMO = process.env.NODE_ENV === "development";
const Context = createContext<ApiaryContextValue | null>(null);

export function useApiaries() {
  const value = useContext(Context);
  if (!value) throw new Error("useApiaries must be used within ApiaryProvider");
  return value;
}

export function ApiaryProvider({ children }: { children: React.ReactNode }) {
  const [apiaries, setApiaries] = useState<Apiary[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const response = await fetch(`${API}/api/apiaries`, { cache: "no-store", headers: LOCAL_DEMO ? { "X-Demo-Seed": "true" } : undefined });
      if (!response.ok) throw new Error();
      const items = await response.json() as Apiary[];
      setApiaries(items);
      const saved = Number(localStorage.getItem(STORAGE_KEY));
      const preferred = Number(new URLSearchParams(window.location.search).get("apiary_id"));
      const id = items.some((item) => item.id === preferred) ? preferred : items.some((item) => item.id === saved) ? saved : items[0]?.id ?? null;
      setSelectedId(id);
      if (id !== null) localStorage.setItem(STORAGE_KEY, String(id));
      else localStorage.removeItem(STORAGE_KEY);
      setError("");
    } catch { setError("Не удалось загрузить список пасек."); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { void refresh(); }, [refresh]);
  const select = useCallback((id: number) => {
    setSelectedId(id);
    localStorage.setItem(STORAGE_KEY, String(id));
    window.dispatchEvent(new CustomEvent("digital-hive-apiary-change", { detail: id }));
  }, []);
  const value = useMemo(() => ({ apiaries, selectedId, selectedApiary: apiaries.find((item) => item.id === selectedId) ?? null, loading, error, refresh, select }), [apiaries, selectedId, loading, error, refresh, select]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
