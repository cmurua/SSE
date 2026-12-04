// Lectura de los parametros de /login: `to` (adonde volver despues de
// ingresar), `error` (por que se volvio al login) y `reason` (por que se
// cerro la sesion). Sin React, para probarla sin montar la pantalla.
//
// Los ponen el backend al volver de CAS (/login?error=cas_rejected), CAS al
// volver del logout por inactividad (/login?reason=idle), AuthProvider al
// vencer la sesion (/login?error=session_expired&to=...) y ProtectedRoute al
// entrar sin sesion a una ruta privada (/login?to=...), pero cualquiera puede
// armar un link a /login con lo que quiera.

export const DEFAULT_RETURN_PATH = "/";

/** `to` si es una ruta del SPA; si no, `/`.
 *
 *  Mismas reglas que safe_return_path del backend
 *  (app/domains/auth/router.py), que es quien decide: el backend vuelve a
 *  sanear `to` antes de redirigir. Repetirlas aca evita mandarle una ruta que
 *  va a descartar, y que un link a /login sirva para sacar al usuario del SSE.
 *
 *  - Una sola `/` al principio: `//sitio.com` es otro host.
 *  - Sin `\` ni caracteres de control: el navegador lee `/\sitio.com` como
 *    `//sitio.com`.
 *  - Sin segmentos `.` o `..`, ni siquiera codificados: el navegador los
 *    resuelve y `/x/../api/...` termina en la API.
 *  - Nada bajo `/api`: se vuelve a una pantalla, no a un endpoint. */
export function safeReturnPath(to: string | null | undefined): string {
  if (!to || !to.startsWith("/") || to.startsWith("//")) return DEFAULT_RETURN_PATH;
  if ([...to].some(isForbiddenChar)) return DEFAULT_RETURN_PATH;

  let path: string;
  try {
    path = decodeURIComponent(to.split(/[?#]/, 1)[0]);
  } catch {
    // Un `%` mal formado: no hay forma de saber que ruta es.
    return DEFAULT_RETURN_PATH;
  }
  const segments = path.split("/");
  if (segments.some((segment) => segment === "." || segment === "..")) return DEFAULT_RETURN_PATH;
  if (segments[1] === "api") return DEFAULT_RETURN_PATH;
  return to;
}

function isForbiddenChar(char: string): boolean {
  const code = char.charCodeAt(0);
  return char === "\\" || code < 0x20 || code === 0x7f;
}

/** Motivos con mensaje propio. `cas_rejected` y `cas_unavailable` los manda el
 *  backend desde /auth/validate; `session_expired`, AuthProvider. */
export const LOGIN_ERRORS = ["cas_rejected", "cas_unavailable", "session_expired"] as const;
export type LoginError = (typeof LOGIN_ERRORS)[number];

/** El motivo de `?error=`, o null si no hay o no es uno conocido. */
export function toLoginError(value: string | null | undefined): LoginError | null {
  return LOGIN_ERRORS.find((error) => error === value) ?? null;
}

/** Motivos del cierre de sesion con mensaje propio. `idle`: el cierre por
 *  inactividad (ADR 0007); lo pone el backend en la vuelta del logout de
 *  CAS, o AuthProvider si el logout lo hizo otra pestana. */
export const LOGIN_REASONS = ["idle"] as const;
export type LoginReason = (typeof LOGIN_REASONS)[number];

/** El motivo de `?reason=`, o null si no hay o no es uno conocido. */
export function toLoginReason(value: string | null | undefined): LoginReason | null {
  return LOGIN_REASONS.find((reason) => reason === value) ?? null;
}
