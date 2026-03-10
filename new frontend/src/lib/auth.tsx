import React, { createContext, useContext, useState, useEffect, useCallback } from "react";
import { auth as authApi } from "./api";
import { isDesktopShell } from "./desktop";

interface AuthState {
  checked: boolean;
  required: boolean;
  authenticated: boolean;
  login: (pin: string) => Promise<boolean>;
  logout: () => void;
}

const AuthContext = createContext<AuthState>({
  checked: false,
  required: false,
  authenticated: false,
  login: async () => false,
  logout: () => {},
});

export function useAuth() {
  return useContext(AuthContext);
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [checked, setChecked] = useState(false);
  const [required, setRequired] = useState(false);
  const [authenticated, setAuthenticated] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        let authRequired = false;
        let lastError: unknown = null;
        for (let attempt = 0; attempt < 4; attempt += 1) {
          try {
            const status = await authApi.status();
            authRequired = status.required;
            lastError = null;
            break;
          } catch (error) {
            lastError = error;
            await new Promise((resolve) => setTimeout(resolve, 300 * (attempt + 1)));
          }
        }
        if (lastError) {
          throw lastError;
        }
        setRequired(authRequired);
        if (!authRequired) {
          setAuthenticated(true);
        } else {
          const existing = localStorage.getItem("jarvis_token");
          if (existing) {
            const { valid } = await authApi.verify();
            setAuthenticated(valid);
            if (!valid) localStorage.removeItem("jarvis_token");
          } else {
            setAuthenticated(false);
          }
        }
      } catch {
        setRequired(isDesktopShell());
        setAuthenticated(!isDesktopShell());
      }
      setChecked(true);
    })();
  }, []);

  useEffect(() => {
    function handleAuthRequired() {
      localStorage.removeItem("jarvis_token");
      setRequired(true);
      setAuthenticated(false);
    }
    window.addEventListener("jarvis-auth-required", handleAuthRequired);
    return () => window.removeEventListener("jarvis-auth-required", handleAuthRequired);
  }, []);

  const login = useCallback(async (pin: string) => {
    try {
      const res = await authApi.login(pin);
      if (res.ok && res.token) {
        localStorage.setItem("jarvis_token", res.token);
        setAuthenticated(true);
        return true;
      }
    } catch {}
    return false;
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem("jarvis_token");
    setAuthenticated(false);
  }, []);

  return (
    <AuthContext.Provider value={{ checked, required, authenticated, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}
