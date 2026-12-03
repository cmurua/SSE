// Aviso de "Se cerro la sesion". La sesion es una cookie httpOnly del backend
// (iniciada con CAS): el frontend no la puede leer, solo se entera de que no
// existe o vencio por un 418 de REST (httpClient) o un cierre 1008 del
// WebSocket (wsClient). Los dos avisan por aca y AuthProvider decide adonde
// ir. Equivale al dialogo "Se cerro la sesion" de los templates de la UNC.
//
// Modulo plano y no contexto de React: httpClient y wsClient no son
// componentes.

let onSessionExpired: (() => void) | null = null;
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
export function setOnSessionExpired(handler: (() => void) | null): void {
  onSessionExpired = handler;
}

/** La sesion ya no existe. Dispara el handler una sola vez. */
export function notifySessionExpired(): void {
  if (leaving || onSessionExpired === null) return;
  leaving = true;
  onSessionExpired();
}

/** Sale del SPA a `url` (navegacion completa, no del router). Desde aca los
 *  avisos de sesion vencida se ignoran. */
export function leavePage(url: string): void {
  leaving = true;
  window.location.assign(url);
}
