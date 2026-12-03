// Contexto de sesion: si hay sesion y de quien es. La sesion es una cookie
// httpOnly del backend, iniciada con CAS de la UNC: aca no hay tokens. Al
// montar pregunta a GET /auth/me; login y logout son navegaciones al backend.
//
// Navega con window.location y no con el router: por eso puede quedar fuera
// de BrowserRouter (App.tsx). La logica esta en authSession.ts.
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { AuthContext, type AuthContextValue } from "./authContext";
import {
  LOADING,
  loadSession,
  login,
  logout,
  reloadIfRestored,
  watchSessionExpiry,
  type AuthState,
} from "./authSession";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>(LOADING);

  useEffect(() => {
    // Abortado al desmontar: StrictMode monta dos veces en desarrollo.
    const controller = new AbortController();
    void loadSession(controller.signal).then((next) => {
      if (!controller.signal.aborted) setState(next);
    });
    return () => controller.abort();
  }, []);

  useEffect(() => watchSessionExpiry(state.status), [state.status]);

  useEffect(() => {
    window.addEventListener("pageshow", reloadIfRestored);
    return () => window.removeEventListener("pageshow", reloadIfRestored);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ status: state.status, user: state.user, error: state.error, login, logout }),
    [state],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
