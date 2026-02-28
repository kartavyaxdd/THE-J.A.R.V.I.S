import React, { createContext, useContext, useState, useEffect, useCallback } from "react";
import { auth as authApi } from "./api";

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
        const { required: authRequired } = await authApi.status();
        setRequired(authRequired);
        if (!authRequired) {
          setAuthenticated(true);
        } else {
          const existing = localStorage.getItem("jarvis_token");
          if (existing) {
            const { valid } = await authApi.verify();
            setAuthenticated(valid);
            if (!valid) localStorage.removeItem("jarvis_token");
          }
        }
      } catch {
        setAuthenticated(true);
      }
      setChecked(true);
    })();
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
