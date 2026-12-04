// Logica de la sesion, sin React: la usa AuthProvider y se prueba sin montar
// componentes (el proyecto no tiene jsdom).
//
// La sesion es una cookie httpOnly del backend, iniciada con CAS de la UNC.
// El frontend no la puede leer: sabe si hay sesion preguntando a
// GET /auth/me, y entra y sale navegando al backend, que redirige a CAS.
import { authApi } from "@/features/auth/services/authApi";
import type { AuthUser } from "@/features/auth/types";
import { ApiError, SESSION_EXPIRED_STATUS } from "@/services/api/httpClient";
import { leavePage, setOnSessionExpired } from "@/services/api/session";

export type AuthStatus = "loading" | "authenticated" | "anonymous";

export type AuthState =
  | { status: "loading"; user: null; error: null }
  | { status: "authenticated"; user: AuthUser; error: null }
  // `error`: no se pudo saber si habia sesion (backend caido, 500). Sin
  // sesion a secas (418) no es un error.
  | { status: "anonymous"; user: null; error: Error | null };

export const LOADING: AuthState = { status: "loading", user: null, error: null };

/** Estado de la sesion segun GET /auth/me. Nunca rechaza. */
export async function loadSession(signal?: AbortSignal): Promise<AuthState> {
  try {
    const user = await authApi.me({ signal });
    return { status: "authenticated", user, error: null };
  } catch (error) {
    if (error instanceof ApiError && error.status === SESSION_EXPIRED_STATUS) {
      return { status: "anonymous", user: null, error: null };
    }
    return {
      status: "anonymous",
      user: null,
      error: error instanceof Error ? error : new Error(String(error)),
    };
  }
}

/** Va al login de CAS, pasando por el backend. Al volver, el backend
 *  redirige a `returnTo`. */
export function login(returnTo = "/"): void {
  leavePage(authApi.loginUrl(returnTo));
}

/** Cierra la sesion del SSE y la de CAS. Es una navegacion y no un fetch: el
 *  navegador tiene que pasar por el /logout de CAS para que se borre su
 *  cookie, o el proximo login entraria sin pedir la contrasena. */
export function logout(): void {
  leavePage(authApi.logoutUrl());
}

type RouteLocation = Pick<Location, "pathname" | "search">;

/** Pantalla de login que, despues de ingresar, vuelve a `location`. La usa
 *  ProtectedRoute al entrar a una ruta privada sin sesion. */
export function loginPageUrl(location: RouteLocation, error?: "session_expired"): string {
  const to = `${location.pathname}${location.search}`;
  return `/login?${new URLSearchParams(error ? { error, to } : { to })}`;
}

/** Pantalla de login con el aviso "Se cerro la sesion" y la ruta a la que
 *  volver despues de ingresar. */
export function sessionExpiredUrl(location: RouteLocation): string {
  return loginPageUrl(location, "session_expired");
}

/** Equivalente al dialogo "Se cerro la sesion" de `front-admin`: lleva al
 *  login cuando un 418 o un cierre 1008 dicen que la sesion ya no existe.
 *  Navegacion completa y no del router: descarta todo el estado de la
 *  sesion anterior (queries, store del reactor, sockets). */
export function goToSessionExpired(): void {
  leavePage(sessionExpiredUrl(window.location));
}

/** Recarga una pagina que el navegador restauro del back-forward cache (p.
 *  ej. con "Atras" desde CAS o desde el logout). Vuelve con el estado de JS
 *  de cuando se fue: la sesion que muestra pudo haberse cerrado, y quedo
 *  marcada como "saliendo" (session.ts), asi que ignoraria el aviso de
 *  sesion vencida. Recargar vuelve a preguntar a GET /auth/me. */
export function reloadIfRestored(event: Pick<PageTransitionEvent, "persisted">): void {
  if (event.persisted) window.location.reload();
}

/** Escucha el aviso de sesion vencida solo mientras hay sesion. Sin sesion
 *  (al cargar, o anonimo) un 418 no es "se cerro la sesion": es que nunca
 *  hubo una, y no hay que redirigir con ese mensaje. Devuelve la limpieza,
 *  para usarla como cuerpo de un useEffect. */
export function watchSessionExpiry(status: AuthStatus): (() => void) | undefined {
  if (status !== "authenticated") return undefined;
  setOnSessionExpired(goToSessionExpired);
  return () => setOnSessionExpired(null);
}
