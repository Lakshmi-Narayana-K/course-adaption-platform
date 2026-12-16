import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { api, tokenStore } from "../api/client";
import type { AuthUser, Meta, Permission } from "../api/types";

interface AuthState {
  user: AuthUser | null;
  meta: Meta | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [loading, setLoading] = useState(true);

  const loadSession = useCallback(async () => {
    if (!tokenStore.get()) {
      setLoading(false);
      return;
    }
    try {
      const [me, metaData] = await Promise.all([api.get<AuthUser>("/auth/me/"), api.get<Meta>("/meta/")]);
      setUser(me);
      setMeta(metaData);
    } catch {
      tokenStore.clear();
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSession();
  }, [loadSession]);

  useEffect(() => {
    const onExpired = () => {
      setUser(null);
      setMeta(null);
    };
    window.addEventListener("session-expired", onExpired);
    return () => window.removeEventListener("session-expired", onExpired);
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const result = await api.post<{ token: string; user: AuthUser }>("/auth/login/", { username, password });
    tokenStore.set(result.token);
    setMeta(await api.get<Meta>("/meta/"));
    setUser(result.user);
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout/");
    } finally {
      tokenStore.clear();
      setUser(null);
    }
  }, []);

  const value = useMemo(() => ({ user, meta, loading, login, logout }), [user, meta, loading, login, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}

export function useCurrentUser(): AuthUser {
  const { user } = useAuth();
  if (!user) throw new Error("No authenticated user");
  return user;
}

/** Permission check mirroring the backend's role → permission table (served on ``/auth/me``). */
export function useCan(): (permission: Permission) => boolean {
  const { user } = useAuth();
  return useCallback((permission: Permission) => Boolean(user?.permissions.includes(permission)), [user]);
}
