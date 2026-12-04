// Unico punto de contacto del frontend con la API REST. Ningun feature debe
// llamar a `fetch` por su cuenta: aca viven la base URL, el header CSRF y la
// deteccion de la sesion vencida.
//
// La sesion es una cookie httpOnly que deja el backend al volver de CAS (ver
// docs/decisions/0003-autenticacion-con-cas.md): el navegador la manda sola,
// porque el SPA y la API comparten origen. El frontend no ve ni guarda
// tokens, y no hay nada que renovar: una sesion vencida se recupera pasando
// de nuevo por CAS.
//
// El cliente es un modulo plano y no un hook, porque lo consumen los services
// de cada feature (features/*/services/*.ts), que no son componentes.
import { notifySessionExpired, sessionEndFromBody } from "./session";

// Relativa (/api/v1): mismo origen. El valor por defecto es el mismo que el
// de .env.example, para que un clon sin .env (p. ej. al correr los tests)
// arme URLs validas.
export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

// Convencion de `connect-cas2`, la libreria de los templates de la UNC: un
// request AJAX sin sesion recibe 418 (app/domains/auth/dependencies.py).
export const SESSION_EXPIRED_STATUS = 418;

// El backend rechaza con 403 un POST/PUT/PATCH/DELETE sin este header: es su
// defensa CSRF (app/main.py). Se manda en todos los requests, como los
// templates de la UNC, para no tener que pensar en cuales hace falta.
const AJAX_HEADER = "X-Client-Ajax";

/** Error de una respuesta no exitosa. Lleva el status para que el llamador
 *  pueda distinguir un 404 de un 500 sin parsear el mensaje. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly body: unknown,
    message?: string,
  ) {
    super(message ?? `La API respondio ${status}`);
    this.name = "ApiError";
  }
}

export interface RequestOptions {
  params?: Record<string, unknown>;
  signal?: AbortSignal;
  /** Que el request termine aunque se cierre la pagina (fetch `keepalive`).
   *  Para avisos chicos que no pueden perderse al cerrar la pestana. */
  keepalive?: boolean;
}

function buildUrl(path: string, params?: Record<string, unknown>): string {
  const url = `${API_BASE_URL}${path}`;
  if (!params) return url;

  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    // Un filtro sin usar no debe viajar como "from=undefined".
    if (value === undefined || value === null || value === "") continue;
    query.append(key, String(value));
  }

  const queryString = query.toString();
  return queryString ? `${url}?${queryString}` : url;
}

async function parseBody(response: Response): Promise<unknown> {
  // 204 y 205 no tienen cuerpo; llamar a .json() ahi tira SyntaxError.
  if (response.status === 204 || response.status === 205) return undefined;

  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) return await response.text();

  try {
    return await response.json();
  } catch {
    // Un JSON mal formado no deberia enmascarar el status real de la respuesta.
    return undefined;
  }
}

/** La respuesta del backend. Un 418 avisa que se cerro la sesion y lanza
 *  ApiError(418); cualquier otro status lo decide el llamador. */
async function send(
  method: "GET" | "POST",
  path: string,
  body: unknown,
  options?: RequestOptions,
): Promise<Response> {
  const headers: Record<string, string> = { [AJAX_HEADER]: "1" };
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const response = await fetch(buildUrl(path, options?.params), {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    // Es el valor por defecto de fetch; explicito porque la sesion depende
    // de que la cookie viaje.
    credentials: "same-origin",
    signal: options?.signal,
    keepalive: options?.keepalive,
  });

  if (response.status === SESSION_EXPIRED_STATUS) {
    // Se avisa Y se rechaza: la UI vuelve al login (o hace el cierre por
    // inactividad, segun `code`), y el llamador no queda esperando datos que
    // no van a llegar.
    const parsed = await parseSessionBody(response);
    notifySessionExpired(sessionEndFromBody(parsed));
    throw new ApiError(response.status, parsed, "Sesion inexistente o vencida");
  }
  return response;
}

/** Cuerpo del 418. Si no se puede leer (p. ej. se aborto el request), igual
 *  hay que avisar: la sesion no existe aunque no se sepa por que. */
async function parseSessionBody(response: Response): Promise<unknown> {
  try {
    return await parseBody(response);
  } catch {
    return undefined;
  }
}


async function request<T>(
  method: "GET" | "POST",
  path: string,
  body: unknown,
  options?: RequestOptions,
): Promise<T> {
  const response = await send(method, path, body, options);
  const parsed = await parseBody(response);
  if (!response.ok) throw new ApiError(response.status, parsed);

  return parsed as T;
}

/** GET de un archivo (p. ej. el CSV de un historico). Pasa por aca y no por
 *  un `<a href>` para que un error (sesion vencida, operacion inexistente)
 *  se pueda mostrar en la pantalla. Un error trae el cuerpo parseado, como
 *  `get`. */
async function requestBlob(path: string, options?: RequestOptions): Promise<Blob> {
  const response = await send("GET", path, undefined, options);
  if (!response.ok) throw new ApiError(response.status, await parseBody(response));
  return response.blob();
}

export const httpClient = {
  get: <T = unknown>(path: string, options?: RequestOptions): Promise<T> =>
    request<T>("GET", path, undefined, options),

  post: <T = unknown>(path: string, body: unknown, options?: RequestOptions): Promise<T> =>
    request<T>("POST", path, body, options),

  getBlob: (path: string, options?: RequestOptions): Promise<Blob> => requestBlob(path, options),
};
