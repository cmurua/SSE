/** Quien tiene la sesion, con los datos que dio CAS al iniciarla. */
export interface AuthUser {
  // `_id` de CAS: la identidad estable del usuario en la UNC.
  id: string;
  // CAS puede no mandarlos; `fullName` siempre viene.
  names: string | null;
  lastNames: string | null;
  fullName: string;
}

/** La sesion abierta: de quien es y cuanto aguanta sin actividad. */
export interface AuthSession {
  user: AuthUser;
  /** Tiempo sin actividad tras el que se cierra la sesion
   *  (`SESSION_IDLE_MINUTES` del backend), en ms. null si el backend no lo
   *  mando o no es valido: el navegador no cuenta, y el servidor igual
   *  cierra la sesion a tiempo. */
  idleTimeoutMs: number | null;
}

/** Respuesta de GET /auth/me (app/domains/auth/schemas.py::Me). */
export interface MeResponse {
  id: string;
  names: string | null;
  last_names: string | null;
  full_name: string;
  idle_timeout_seconds: number;
}

export function toAuthSession(response: MeResponse): AuthSession {
  return {
    user: {
      id: response.id,
      names: response.names,
      lastNames: response.last_names,
      fullName: response.full_name,
    },
    idleTimeoutMs: toTimeoutMs(response.idle_timeout_seconds),
  };
}

function toTimeoutMs(seconds: unknown): number | null {
  return typeof seconds === "number" && Number.isFinite(seconds) && seconds > 0
    ? seconds * 1000
    : null;
}

/** Motivo del logout. Solo hay uno: el cierre por inactividad, que vuelve a
 *  `/login?reason=idle`. */
export type LogoutReason = "idle";
