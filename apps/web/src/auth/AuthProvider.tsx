import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import type { components } from "@oualimp/contracts";

import { api, SESSION_EXPIRED_EVENT } from "../api/client";
import { ApiError, errorCode } from "../api/errors";

export type Me = components["schemas"]["MeOut"];
export type Role = Me["role"];

interface AuthState {
  user: Me | null;
  loading: boolean;
  /** True when the user was sent back to login because their session expired. */
  expired: boolean;
  login(username: string, password: string): Promise<void>;
  logout(): Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);
const ME_KEY = ["auth", "me"];

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [expired, setExpired] = useState(false);

  const me = useQuery({
    queryKey: ME_KEY,
    queryFn: async (): Promise<Me | null> => {
      const { data, response } = await api.GET("/api/auth/me");
      if (response.status === 401) return null;
      if (!data) throw new ApiError("unknown");
      return data;
    },
    retry: false,
    staleTime: Infinity,
  });

  useEffect(() => {
    const onExpired = () => {
      setExpired(true);
      queryClient.setQueryData(ME_KEY, null);
    };
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired);
  }, [queryClient]);

  const login = useCallback(
    async (username: string, password: string) => {
      const { data, error } = await api.POST("/api/auth/login", { body: { username, password } });
      if (!data) throw new ApiError(errorCode(error));
      setExpired(false);
      queryClient.setQueryData(ME_KEY, data);
    },
    [queryClient],
  );

  const logout = useCallback(async () => {
    await api.POST("/api/auth/logout");
    queryClient.setQueryData(ME_KEY, null);
    // Drop every other cached response so the next user never sees this user's data.
    queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== ME_KEY[0] });
  }, [queryClient]);

  const value = useMemo<AuthState>(
    () => ({ user: me.data ?? null, loading: me.isPending, expired, login, logout }),
    [me.data, me.isPending, expired, login, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
