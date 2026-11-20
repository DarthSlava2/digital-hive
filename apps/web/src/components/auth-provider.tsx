"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const DEVICE_KEY = "digital-hive-device-token";
const TOKEN_KEY = "digital-hive-access-token";
const LOCAL_DEMO = process.env.NODE_ENV === "development";

export type UserProfile = { id: number; email: string; name: string; full_name?: string; phone?: string | null; bio?: string | null; avatar_url?: string | null; role?: string };
type AuthContextValue = { user: UserProfile | null; loading: boolean; token: string | null; refresh: () => Promise<void>; login: (token: string, user?: UserProfile) => Promise<void>; logout: () => Promise<void>; request: (path: string, init?: RequestInit) => Promise<Response> };
const AuthContext = createContext<AuthContextValue | null>(null);

function deviceId() {
  return localStorage.getItem(DEVICE_KEY) || "";
}

export function AuthProvider({ children }: Readonly<{ children: React.ReactNode }>) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const request = useCallback((path: string, init: RequestInit = {}) => {
    const headers = new Headers(init.headers);
    if (LOCAL_DEMO && path !== "/api/users/me" && path !== "/api/auth/me") headers.set("X-Demo-Seed", "true");
    const device = deviceId(); if (device) headers.set("X-Device-Token", device);
    if (token) headers.set("Authorization", `Bearer ${token}`);
    return fetch(`${API}${path}`, { ...init, headers, credentials: "include", cache: "no-store" });
  }, [token]);

  const refresh = useCallback(async () => {
    const stored = localStorage.getItem(TOKEN_KEY);
    if (stored) setToken(stored);
    const headers = new Headers(); const device = deviceId(); if (device) headers.set("X-Device-Token", device);
    if (stored) headers.set("Authorization", `Bearer ${stored}`);
    const response = await fetch(`${API}/api/users/me`, { headers, credentials: "include", cache: "no-store" });
    if (response.ok) { const profile = await response.json() as UserProfile & { access_token?: string }; if (profile.access_token) { localStorage.setItem(TOKEN_KEY, profile.access_token); setToken(profile.access_token); } setUser({ ...profile, name: profile.full_name || profile.name }); }
    else if (response.status === 401) {
      await fetch(`${API}/api/auth/logout`, { method: "POST", headers, credentials: "include", cache: "no-store" }).catch(() => undefined);
      setUser(null); setToken(null); localStorage.removeItem(TOKEN_KEY);
    }
  }, []);

  useEffect(() => { refresh().catch(() => setUser(null)).finally(() => setLoading(false)); }, [refresh]);

  const login = useCallback(async (accessToken: string, profile?: UserProfile) => {
    localStorage.setItem(TOKEN_KEY, accessToken);
    setToken(accessToken);
    if (profile) setUser({ ...profile, name: profile.full_name || profile.name });
    else {
      const headers = new Headers({ Authorization: `Bearer ${accessToken}` });
      if (LOCAL_DEMO) headers.set("X-Demo-Seed", "true");
      const response = await fetch(`${API}/api/users/me`, { headers, credentials: "include", cache: "no-store" });
      if (!response.ok) throw new Error("Не удалось загрузить профиль.");
      const profile = await response.json() as UserProfile; setUser({ ...profile, name: profile.full_name || profile.name });
    }
  }, []);

  const logout = useCallback(async () => {
    try { await request("/api/auth/logout", { method: "POST" }); } finally { localStorage.removeItem(TOKEN_KEY); setToken(null); setUser(null); }
  }, [request]);

  const value = useMemo(() => ({ user, loading, token, refresh, login, logout, request }), [user, loading, token, refresh, login, logout, request]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used within AuthProvider");
  return context;
}
