import { useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import type { components } from "@oualimp/contracts";

import { api, SESSION_LOST_EVENT } from "../api/client";
import { ApiError, errorCode } from "../api/errors";
import { applyAppBadge } from "../notifications/useAppBadge";
import { currentSubscription, unsubscribePush } from "../notifications/push";
import { persister, wipeDeviceData } from "../offline/persist";

export type Me = components["schemas"]["MeOut"];
export type Role = Me["role"];

interface AuthState {
  user: Me | null;
  loading: boolean;
  /** True when a signed-in user was sent back to login because their session ended. */
  expired: boolean;
  /** Id of the user whose session last ended here; only they are sent back to where they were. */
  lastUserId: string | null;
  login(username: string, password: string): Promise<void>;
  logout(): Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);
export const ME_KEY = ["auth", "me"];

/** Ends the local session: no user, and no cached data left for the next person on this PC. */
function dropSession(queryClient: QueryClient) {
  queryClient.setQueryData(ME_KEY, null);
  queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== ME_KEY[0] });
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [expired, setExpired] = useState(false);

  const me = useQuery({
    queryKey: ME_KEY,
    meta: { shell: true },
    queryFn: async (): Promise<Me | null> => {
      const { data, response } = await api.GET("/api/auth/me");
      if (response.status === 401) return null;
      if (!data) throw new ApiError("unknown");
      return data;
    },
    retry: false,
    staleTime: Infinity,
  });

  const signedIn = useRef(false);
  signedIn.current = Boolean(me.data);
  const lastUserId = useRef<string | null>(null);
  if (me.data) lastUserId.current = me.data.id;

  useEffect(() => {
    const onSessionLost = () => {
      if (signedIn.current) setExpired(true);
      dropSession(queryClient);
      // The saved dashboard belongs to the session that ended; best effort, the next login also starts clean.
      void Promise.resolve(persister.removeClient()).catch((e: unknown) =>
        console.error("Could not wipe the data saved on this device", e),
      );
    };
    window.addEventListener(SESSION_LOST_EVENT, onSessionLost);
    return () => window.removeEventListener(SESSION_LOST_EVENT, onSessionLost);
  }, [queryClient]);

  const login = useCallback(
    async (username: string, password: string) => {
      const { data, error } = await api.POST("/api/auth/login", { body: { username, password } });
      if (!data) throw new ApiError(errorCode(error));
      dropSession(queryClient);
      setExpired(false);
      queryClient.setQueryData(ME_KEY, data);
    },
    [queryClient],
  );

  const logout = useCallback(async () => {
    // The saved dashboard goes first; if that fails the person is still signed out.
    try {
      await wipeDeviceData(queryClient);
    } catch (e) {
      console.error("Could not wipe the data saved on this device", e);
    }
    // This device stops receiving this person's notifications. The endpoint also goes to logout, which drops it server-side if the DELETE failed.
    let endpoint: string | undefined;
    try {
      const sub = await currentSubscription();
      endpoint = sub?.endpoint;
      await unsubscribePush(sub);
    } catch (e) {
      console.error("Could not remove this device's push subscription", e);
    }
    // The next person on this device must not inherit the Admin's count.
    applyAppBadge(0);
    try {
      await api.POST("/api/auth/logout", { body: endpoint ? { endpoint } : undefined });
    } finally {
      dropSession(queryClient);
    }
  }, [queryClient]);

  const value = useMemo<AuthState>(
    () => ({
      user: me.data ?? null,
      loading: me.isPending,
      expired,
      lastUserId: lastUserId.current,
      login,
      logout,
    }),
    [me.data, me.isPending, expired, login, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
