import React, { createContext, useContext, useState, useEffect, useCallback } from "react";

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
  const [required] = useState(false);
  const [authenticated, setAuthenticated] = useState(true);

  useEffect(() => {
    setChecked(true);
  }, []);

  useEffect(() => {
    function handleAuthRequired() {
      localStorage.removeItem("jarvis_token");
      setAuthenticated(true);
    }
    window.addEventListener("jarvis-auth-required", handleAuthRequired);
    return () => window.removeEventListener("jarvis-auth-required", handleAuthRequired);
  }, []);

  const login = useCallback(async (pin: string) => {
    setAuthenticated(true);
    return false;
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem("jarvis_token");
    setAuthenticated(true);
  }, []);

  return (
    <AuthContext.Provider value={{ checked, required, authenticated, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}
