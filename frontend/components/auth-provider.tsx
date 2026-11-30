"use client";

import { onAuthStateChanged, type Auth, type User } from "firebase/auth";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

import { getFirebaseAuth } from "@/lib/firebase";

type AuthState =
  | { status: "loading" }
  | { status: "unavailable" }
  | { status: "ready"; auth: Auth; user: User | null };

const AuthContext = createContext<AuthState>({ status: "loading" });

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: "loading" });

  useEffect(() => {
    try {
      const auth = getFirebaseAuth();
      return onAuthStateChanged(
        auth,
        (user) => setState({ status: "ready", auth, user }),
        () => setState({ status: "unavailable" }),
      );
    } catch {
      // A local configuration error should leave a usable sign-in page.
      queueMicrotask(() => setState({ status: "unavailable" }));
    }
  }, []);

  return <AuthContext.Provider value={state}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}
