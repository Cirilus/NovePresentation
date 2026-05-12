"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { clearAuthToken, getAuthToken, setAuthToken } from "@/lib/auth";
import { getCurrentUser, login } from "@/lib/api";
import { AuthUser } from "@/lib/types";

interface SessionContextValue {
  user: AuthUser | null;
  authChecked: boolean;
  isAuthenticating: boolean;
  loginUser: (username: string, password: string) => Promise<void>;
  logoutUser: () => void;
}

const SessionContext = createContext<SessionContextValue | undefined>(undefined);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [isAuthenticating, setIsAuthenticating] = useState(false);

  useEffect(() => {
    let cancelled = false;

    const restoreSession = async () => {
      const token = getAuthToken();
      if (!token) {
        if (!cancelled) {
          setAuthChecked(true);
        }
        return;
      }

      try {
        const currentUser = await getCurrentUser();
        if (!cancelled) {
          setUser(currentUser);
        }
      } catch {
        clearAuthToken();
        if (!cancelled) {
          setUser(null);
        }
      } finally {
        if (!cancelled) {
          setAuthChecked(true);
        }
      }
    };

    void restoreSession();

    return () => {
      cancelled = true;
    };
  }, []);

  const loginUser = useCallback(async (username: string, password: string) => {
    setIsAuthenticating(true);
    try {
      const session = await login(username, password);
      setAuthToken(session.access_token);
      setUser(session.user);
      setAuthChecked(true);
    } finally {
      setIsAuthenticating(false);
    }
  }, []);

  const logoutUser = useCallback(() => {
    clearAuthToken();
    setUser(null);
    setAuthChecked(true);
  }, []);

  const value = useMemo<SessionContextValue>(
    () => ({
      user,
      authChecked,
      isAuthenticating,
      loginUser,
      logoutUser,
    }),
    [user, authChecked, isAuthenticating, loginUser, logoutUser],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const context = useContext(SessionContext);
  if (!context) {
    throw new Error("useSession must be used within SessionProvider");
  }
  return context;
}
