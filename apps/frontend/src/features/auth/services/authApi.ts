// Unico punto de contacto con /auth/*. El login es con CAS de la UNC y lo
// resuelve el backend: el frontend no ve ni el ticket ni un token, y no tiene
// pagina de callback (ver docs/decisions/0003-autenticacion-con-cas.md).
//
// /login y /logout no se llaman con fetch: son navegaciones, porque
// redirigen a CAS. Por eso aca solo se arman sus URLs.
import { ENDPOINTS } from "@/services/api/endpoints";
import { API_BASE_URL, httpClient, type RequestOptions } from "@/services/api/httpClient";
import { toAuthSession, type AuthSession, type LogoutReason, type MeResponse } from "../types";

export const authApi = {
  /** La sesion: el usuario y su tiempo de inactividad. Sin sesion, rechaza
   *  con ApiError(418). */
  me: async (options?: RequestOptions): Promise<AuthSession> =>
    toAuthSession(await httpClient.get<MeResponse>(ENDPOINTS.auth.me, options)),

  /** Avisa actividad del usuario: es lo unico que extiende la sesion
   *  (ADR 0007). Cuando mandarlo lo decide services/activity.ts. Con
   *  `keepalive`: el ultimo aviso puede salir al cerrar la pestana. */
  activity: async (): Promise<void> => {
    await httpClient.post<void>(ENDPOINTS.auth.activity, undefined, { keepalive: true });
  },

  /** Inicia el login. Al volver de CAS, el backend redirige a `to` (una ruta
   *  del SPA; si no lo es, a `/`). */
  loginUrl: (to: string): string =>
    `${API_BASE_URL}${ENDPOINTS.auth.login}?${new URLSearchParams({ to })}`,

  /** Cierra la sesion del SSE y la de CAS, y vuelve a /login (con
   *  `?reason=idle` si fue por inactividad). */
  logoutUrl: (reason?: LogoutReason): string => {
    const url = `${API_BASE_URL}${ENDPOINTS.auth.logout}`;
    return reason ? `${url}?${new URLSearchParams({ reason })}` : url;
  },
};
