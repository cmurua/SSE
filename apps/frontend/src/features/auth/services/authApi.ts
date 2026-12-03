// Unico punto de contacto con /auth/*. El login es con CAS de la UNC y lo
// resuelve el backend: el frontend no ve ni el ticket ni un token, y no tiene
// pagina de callback (ver docs/decisions/0003-autenticacion-con-cas.md).
//
// /login y /logout no se llaman con fetch: son navegaciones, porque
// redirigen a CAS. Por eso aca solo se arman sus URLs.
import { ENDPOINTS } from "@/services/api/endpoints";
import { API_BASE_URL, httpClient, type RequestOptions } from "@/services/api/httpClient";
import { toAuthUser, type AuthUser, type MeResponse } from "../types";

export const authApi = {
  /** Usuario de la sesion. Sin sesion, rechaza con ApiError(418). */
  me: async (options?: RequestOptions): Promise<AuthUser> =>
    toAuthUser(await httpClient.get<MeResponse>(ENDPOINTS.auth.me, options)),

  /** Inicia el login. Al volver de CAS, el backend redirige a `to` (una ruta
   *  del SPA; si no lo es, a `/`). */
  loginUrl: (to: string): string =>
    `${API_BASE_URL}${ENDPOINTS.auth.login}?${new URLSearchParams({ to })}`,

  /** Cierra la sesion del SSE y la de CAS, y vuelve a /login. */
  logoutUrl: (): string => `${API_BASE_URL}${ENDPOINTS.auth.logout}`,
};
