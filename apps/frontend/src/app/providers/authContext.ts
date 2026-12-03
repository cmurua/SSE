// Contexto de sesion y su hook. Aparte de AuthProvider para que el .tsx solo
// exporte componentes (Fast Refresh de Vite).
import { createContext, useContext } from "react";
import type { AuthUser } from "@/features/auth/types";
import type { AuthStatus } from "./authSession";

export interface AuthContextValue {
  status: AuthStatus;
  user: AuthUser | null;
  /** No se pudo verificar la sesion (backend caido, error inesperado). */
  error: Error | null;
  /** Navega al login de CAS; al volver se va a `returnTo` (por defecto `/`). */
  login: (returnTo?: string) => void;
  /** Navega al logout del backend, que cierra tambien la sesion de CAS. */
  logout: () => void;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuthContext() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuthContext debe usarse dentro de AuthProvider");
  return ctx;
}
