// Aviso de "Se cerro la sesion". La sesion es una cookie httpOnly del backend
// (iniciada con CAS): el frontend no la puede leer, solo se entera de que no
// existe o vencio por un 418 de REST (httpClient) o un cierre 1008 del
// WebSocket (wsClient). Los dos avisan por aca y AuthProvider decide adonde
// ir. Equivale al dialogo "Se cerro la sesion" de los templates de la UNC.
//
// Tambien avisa por aca el cierre por inactividad (useIdleTimer): el de esta
// pestana y el que hizo otra. Asi, de todos los avisos que llegan casi a la
// vez, solo el primero navega.
//
// Modulo plano y no contexto de React: httpClient y wsClient no son
// componentes.

/** Como termino la sesion (docs/decisions/0007-inactividad-de-sesion.md):
 *
 * - `expired`: el vencimiento comun (sin sesion, vencimiento absoluto,
 *   logout en otra pestana, Single Logout). Se vuelve al login.
 * - `idle`: vencio por inactividad, lo detecto esta pestana o el servidor.
 *   Hay que hacer el logout con `reason=idle`: la sesion de CAS sigue
 *   abierta y hay que cerrarla.
 * - `idle_elsewhere`: otra pestana ya hizo ese logout. Se va directo a
 *   `/login?reason=idle`, sin volver a pasar por el logout. */
export type SessionEnd = "expired" | "idle" | "idle_elsewhere";

/** `code` del 418 y motivo del cierre 1008 de una sesion que vencio por
 *  inactividad (SessionIdleError en app/core/exceptions.py). */
export const SESSION_IDLE_CODE = "session_idle";

/** Que dice el `code` de un 418, o el motivo de un cierre 1008. Cualquier
 *  otro valor (o ninguno) es el vencimiento comun: el resto de los motivos
 *  del 1008 son texto para humanos. */
export function sessionEndFromCode(code: unknown): SessionEnd {
  return code === SESSION_IDLE_CODE ? "idle" : "expired";
}

/** Lo mismo, a partir del cuerpo de un 418 (`{detail, code}`). El SPA
 *  decide por `code` y no por `detail`, que es texto para humanos. */
export function sessionEndFromBody(body: unknown): SessionEnd {
  const code = typeof body === "object" && body !== null ? (body as { code?: unknown }).code : undefined;
  return sessionEndFromCode(code);
}

let onSessionExpired: ((end: SessionEnd) => void) | null = null;
// Si la cuenta de inactividad de esta pestana ya se cumplio. La registra
// useIdleTimer mientras cuenta.
let idleOverdue: (() => boolean) | null = null;
// La pagina ya se esta yendo (al login, a CAS o al logout). Desde ahi todo
// aviso se ignora: varias requests y sockets se enteran de la misma sesion
// vencida casi a la vez, y un segundo window.location.assign() pisaria la
// navegacion en curso. En particular la del logout: el backend cierra los
// WebSocket con 1008 antes de responder, y sin esto ese 1008 cancelaria la
// ida a CAS, que es lo que cierra la sesion de CAS.
let leaving = false;

/** Lo registra AuthProvider mientras hay sesion. Sin handler, el aviso no
 *  hace nada: el 418 de GET /auth/me al cargar sin sesion no es "se cerro la
 *  sesion", es que nunca hubo una. */
export function setOnSessionExpired(handler: ((end: SessionEnd) => void) | null): void {
  onSessionExpired = handler;
}

/** Lo registra useIdleTimer: dice si la cuenta de inactividad ya se
 *  cumplio. null al dejar de contar. */
export function setIdleOverdue(probe: (() => boolean) | null): void {
  idleOverdue = probe;
}

/** La sesion ya no existe. Dispara el handler una sola vez.
 *
 *  Un vencimiento comun con la cuenta de inactividad ya cumplida se trata
 *  como inactividad. Solo el primero que detecta la sesion inactiva recibe
 *  `session_idle`: el backend la borra, y lo que llega despues es
 *  `session_required`. Al volver de una suspension de la PC, por ejemplo,
 *  el `session_idle` se lo puede haber llevado el WebSocket mientras la PC
 *  dormia, y la primera noticia ser un 418 comun. Sin esto, la sesion de CAS
 *  quedaria abierta. */
export function notifySessionExpired(end: SessionEnd = "expired"): void {
  if (leaving || onSessionExpired === null) return;
  leaving = true;
  onSessionExpired(end === "expired" && idleOverdue?.() ? "idle" : end);
}

/** Sale del SPA a `url` (navegacion completa, no del router). Desde aca los
 *  avisos de sesion vencida se ignoran. */
export function leavePage(url: string): void {
  leaving = true;
  window.location.assign(url);
}
