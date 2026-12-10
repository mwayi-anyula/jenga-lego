import { createContext, useContext, useEffect, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, onUnauthorized } from "./api";
import type { Me } from "./types";

interface AuthValue {
  me: Me | null;
  loading: boolean;
  needsSetup: boolean;
  refresh: () => Promise<unknown>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const meQuery = useQuery({
    queryKey: ["me"],
    queryFn: async () => {
      try {
        return await api<Me>("/auth/me");
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null;
        throw e;
      }
    },
    staleTime: 60_000,
    retry: false,
  });
  const setupQuery = useQuery({
    queryKey: ["setup-status"],
    queryFn: () => api<{ needs_setup: boolean }>("/auth/setup-status"),
    enabled: meQuery.data === null,
    staleTime: 30_000,
  });

  useEffect(() => {
    onUnauthorized(() => {
      if (qc.getQueryData(["me"])) {
        qc.setQueryData(["me"], null);
        qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" });
      }
    });
  }, [qc]);

  const value: AuthValue = {
    me: meQuery.data ?? null,
    loading: meQuery.isLoading || (meQuery.data === null && setupQuery.isLoading),
    needsSetup: !!setupQuery.data?.needs_setup,
    refresh: () => meQuery.refetch(),
    logout: async () => {
      await api("/auth/logout", { method: "POST" }).catch(() => undefined);
      // Keep the "me" query (its observer drives the app) and drop everything else.
      // qc.clear() would detach that observer and leave the old user on screen.
      qc.setQueryData(["me"], null);
      qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" });
    },
  };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside provider");
  return ctx;
}

export function useMe(): Me {
  const { me } = useAuth();
  if (!me) throw new Error("not signed in");
  return me;
}
