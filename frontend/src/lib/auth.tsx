import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, tokenStore } from "./api";
import type { Tokens, User } from "./types";

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (full_name: string, email: string, password: string) => Promise<void>;
  logout: () => void;
  reload: () => Promise<void>;
}

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const qc = useQueryClient();

  const reload = useCallback(async () => {
    if (!tokenStore.get()) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      setUser(await api<User>("/api/auth/me"));
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
    const onLogout = () => setUser(null);
    window.addEventListener("vocahire:logout", onLogout);
    return () => window.removeEventListener("vocahire:logout", onLogout);
  }, [reload]);

  const login = useCallback(async (email: string, password: string) => {
    tokenStore.set(await api<Tokens>("/api/auth/login", { method: "POST", json: { email, password } }));
    await reload();
  }, [reload]);

  const register = useCallback(async (full_name: string, email: string, password: string) => {
    tokenStore.set(await api<Tokens>("/api/auth/register", { method: "POST", json: { full_name, email, password } }));
    await reload();
  }, [reload]);

  const logout = useCallback(() => {
    tokenStore.set(null);
    setUser(null);
    qc.clear();
  }, [qc]);

  const value = useMemo(() => ({ user, loading, login, register, logout, reload }), [user, loading, login, register, logout, reload]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth must be used inside AuthProvider");
  return v;
}
