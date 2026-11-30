// Contexto de sesion y su hook. Aparte de AuthProvider para que el .tsx solo
// exporte componentes (Fast Refresh de Vite).
import { createContext, useContext } from "react";

export interface AuthContextValue {
  user: { username: string } | null;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuthContext() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuthContext debe usarse dentro de AuthProvider");
  return ctx;
}
