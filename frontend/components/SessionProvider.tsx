"use client";

import { createContext, useContext, type ReactNode } from "react";
import type { Session } from "@/lib/types";
import { useApi } from "@/lib/useApi";

type SessionValue = {
  email: string | null;
  loading: boolean;
  reload: () => void;
};

const SessionContext = createContext<SessionValue>({
  email: null,
  loading: true,
  reload: () => {},
});

/** Load the login once, and share it with every component. */
export function SessionProvider({ children }: { children: ReactNode }) {
  const { data, loading, reload } = useApi<Session>("/auth/me");
  return (
    <SessionContext value={{ email: data?.email ?? null, loading, reload }}>
      {children}
    </SessionContext>
  );
}

export const useSession = () => useContext(SessionContext);
