import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import type { AuthContextType, UserProfile } from "./types";

const API_ORIGIN = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
const BASE = API_ORIGIN ? `${API_ORIGIN}/api/v1` : "/api/v1";
const STORAGE_KEY = "ai_news_token";
const AUTH_CHECK_TIMEOUT_MS = 5000;

function normalizeErrorMessage(payload: unknown): string {
  if (typeof payload === "string") return payload;
  if (Array.isArray(payload)) {
    return payload
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object") {
          const msg = (item as { msg?: string; detail?: string }).msg ?? (item as { detail?: string }).detail;
          if (msg) return String(msg);
          return JSON.stringify(item);
        }
        return String(item);
      })
      .join("; ");
  }
  if (payload && typeof payload === "object") {
    const msg = (payload as { detail?: string; message?: string }).detail ?? (payload as { message?: string }).message;
    if (msg) return String(msg);
    return JSON.stringify(payload);
  }
  return "Request failed";
}

async function checkSession(token: string): Promise<UserProfile> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), AUTH_CHECK_TIMEOUT_MS);
  try {
    const response = await fetch(`${BASE}/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
      signal: controller.signal,
    });
    if (!response.ok) throw new Error("Invalid token");
    return response.json();
  } finally {
    window.clearTimeout(timeout);
  }
}

const AuthContext = createContext<AuthContextType>({
  user: null,
  token: null,
  login: async () => {},
  register: async () => {},
  logout: () => {},
  loading: true,
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [token, setToken] = useState<string | null>(() => localStorage.getItem(STORAGE_KEY));
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (token) {
      checkSession(token)
        .then((data: UserProfile) => setUser(data))
        .catch(() => {
          localStorage.removeItem(STORAGE_KEY);
          setToken(null);
          setUser(null);
        })
        .finally(() => setLoading(false));
    } else {
      setLoading(false);
    }
  }, [token]);

  async function login(email: string, password: string) {
    const res = await fetch(`${BASE}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Login failed" }));
      throw new Error(normalizeErrorMessage((err as { detail?: unknown }).detail ?? err) || "Login failed");
    }
    const data = await res.json();
    localStorage.setItem(STORAGE_KEY, data.token);
    setToken(data.token);
    setUser(data.user);
  }

  async function register(email: string, password: string, name: string) {
    const res = await fetch(`${BASE}/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, name }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Registration failed" }));
      throw new Error(normalizeErrorMessage((err as { detail?: unknown }).detail ?? err) || "Registration failed");
    }
    const data = await res.json();
    localStorage.setItem(STORAGE_KEY, data.api_token);
    setToken(data.api_token);
    setUser(data);
  }

  function logout() {
    if (token) {
      // Best-effort: invalidate the token server-side, but don't block
      // logging out locally if the network call fails.
      fetch(`${BASE}/auth/logout`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      }).catch(() => {});
    }
    localStorage.removeItem(STORAGE_KEY);
    setToken(null);
    setUser(null);
  }

  return (
    <AuthContext.Provider value={{ user, token, login, register, logout, loading }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
