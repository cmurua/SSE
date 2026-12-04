// Contexto de sesion: si hay sesion y de quien es. La sesion es una cookie
// httpOnly del backend, iniciada con CAS de la UNC: aca no hay tokens. Al
// montar pregunta a GET /auth/me; login y logout son navegaciones al backend.
//
// Navega con window.location y no con el router: por eso puede quedar fuera
// de BrowserRouter (App.tsx). La logica esta en authSession.ts.
//
// Con sesion, cuenta la inactividad (useIdleTimer, ADR 0007): al cumplirse
// el tiempo hace logout("idle"), que cierra tambien la sesion de CAS.
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useIdleTimer, WARN_BEFORE_MS } from "@/features/auth/hooks/useIdleTimer";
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

  // Solo con sesion: sin ella, idleTimeoutMs es null y no cuenta nada.
  const idle = useIdleTimer(state.idleTimeoutMs, WARN_BEFORE_MS);

  useEffect(() => {
    window.addEventListener("pageshow", reloadIfRestored);
    return () => window.removeEventListener("pageshow", reloadIfRestored);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ status: state.status, user: state.user, error: state.error, login, logout, idle }),
    [state, idle],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
