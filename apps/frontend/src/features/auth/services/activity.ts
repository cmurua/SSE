// Actividad del usuario para el cierre de sesion por inactividad
// (docs/decisions/0007-inactividad-de-sesion.md). Sin React: lo usa
// useIdleTimer y se prueba con timers simulados.
//
// - markActivity(): actividad que no es un evento de la pagina. Hoy, mirar
//   Tiempo Real en vivo (D1): la pantalla lo llama mientras se cumple
//   countsAsLiveViewing() (features/realtime/services/realtimePage.ts).
// - El canal entre pestanas (`BroadcastChannel("sse-session")`).
// - Cuando avisar la actividad al servidor (createActivityReporter).

// --- Actividad por visualizacion en vivo ------------------------------------

const activityListeners = new Set<() => void>();

/** Cuenta como actividad del usuario, igual que mover el mouse. La llama
 *  Tiempo Real con la pestana visible y muestras llegando (D1). Sin una
 *  sesion activa (nadie escuchando) no hace nada. */
export function markActivity(): void {
  for (const listener of activityListeners) listener();
}

/** Escucha markActivity(). Devuelve la funcion para dejar de escuchar. */
export function onActivity(listener: () => void): () => void {
  activityListeners.add(listener);
  return () => activityListeners.delete(listener);
}

// --- Canal entre pestanas ----------------------------------------------------

export const SESSION_CHANNEL_NAME = "sse-session";

/**
 * Mensajes entre pestanas del SSE:
 *
 * - `activity`: hubo actividad en `at` (epoch ms). Reinicia la cuenta en
 *   todas. Con `sentAt`, ademas se aviso al servidor en ese instante: la
 *   ventana de un minuto entre envios es comun a todas las pestanas.
 * - `warning`: aparecio el aviso, contando desde `lastActivityAt`. Las demas
 *   lo muestran a la vez. Se cierra con un `activity` ("Seguir conectado").
 * - `closed`: esta pestana hizo el logout por inactividad. Las demas van
 *   directo a `/login?reason=idle`.
 *
 * Todas comparten el reloj (`Date.now()` de la misma PC), asi que los
 * instantes valen igual en cualquier pestana.
 */
export type SessionMessage =
  | { type: "activity"; at: number; sentAt: number | null }
  | { type: "warning"; lastActivityAt: number }
  | { type: "closed" };

export interface SessionChannel {
  post(message: SessionMessage): void;
  /** Escucha los mensajes de las demas pestanas (no los propios).
   *  Devuelve la funcion para dejar de escuchar. */
  listen(listener: (message: SessionMessage) => void): () => void;
}

function isTimestamp(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

/** El mensaje, si respeta el formato. Una pestana con otra version del SPA
 *  (abierta antes de un despliegue) podria mandar otra cosa. */
export function parseSessionMessage(data: unknown): SessionMessage | null {
  if (typeof data !== "object" || data === null) return null;
  const message = data as Record<string, unknown>;
  switch (message.type) {
    case "activity":
      if (!isTimestamp(message.at)) return null;
      if (message.sentAt !== null && !isTimestamp(message.sentAt)) return null;
      return { type: "activity", at: message.at, sentAt: message.sentAt };
    case "warning":
      return isTimestamp(message.lastActivityAt)
        ? { type: "warning", lastActivityAt: message.lastActivityAt }
        : null;
    case "closed":
      return { type: "closed" };
    default:
      return null;
  }
}

/** El canal sobre un BroadcastChannel. null si el navegador no lo tiene:
 *  cada pestana cuenta por su cuenta, y el servidor sigue cerrando la sesion
 *  a tiempo. */
export function openSessionChannel(name = SESSION_CHANNEL_NAME): SessionChannel | null {
  if (typeof BroadcastChannel === "undefined") return null;
  const channel = new BroadcastChannel(name);
  return {
    post: (message) => channel.postMessage(message),
    listen: (listener) => {
      const onMessage = (event: MessageEvent) => {
        const message = parseSessionMessage(event.data);
        if (message !== null) listener(message);
      };
      channel.addEventListener("message", onMessage);
      return () => channel.removeEventListener("message", onMessage);
    },
  };
}

// Uno solo por pestana: un BroadcastChannel no recibe sus propios mensajes,
// pero si los de otro objeto de la misma pestana. Con uno solo, el `closed`
// que manda esta pestana no le vuelve a ella.
let sharedChannel: SessionChannel | null | undefined;

/** El canal de esta pestana. */
export function sessionChannel(): SessionChannel | null {
  if (sharedChannel === undefined) sharedChannel = openSessionChannel();
  return sharedChannel;
}

/** Avisa a las demas pestanas que esta hace el logout por inactividad. */
export function announceIdleLogout(): void {
  sessionChannel()?.post({ type: "closed" });
}

// --- Avisos al servidor ------------------------------------------------------

/** Como mucho un aviso a POST /auth/activity por ventana. El servidor
 *  descarta los que llegan a menos de 30 s del anterior (la mitad, a
 *  proposito: ver ADR 0007). */
export const ACTIVITY_WINDOW_MS = 60_000;

export interface ActivityReporterOptions {
  /** POST /auth/activity. Si falla, no se reintenta: un 418 ya lo atiende
   *  httpClient, y tras un error de red alcanza con el aviso siguiente. */
  send: () => Promise<unknown>;
  /** Se mando un aviso en `at`. Para contarselo a las demas pestanas. */
  onSent?: (at: number) => void;
  windowMs?: number;
}

export interface ActivityReporter {
  /** Hubo actividad. Si paso la ventana desde el ultimo aviso, avisa en el
   *  momento; si no, al terminar la ventana. true si aviso en el momento. */
  report(): boolean;
  /** Avisa en el momento, sin esperar la ventana ("Seguir conectado"). */
  sendNow(): void;
  /** Otra pestana aviso en `at`: la ventana corre desde ahi. */
  sentElsewhere(at: number): void;
  /** Si hay actividad sin avisar, la avisa ya, sin esperar el final de la
   *  ventana. Para cuando se cierra la pestana: ese aviso se perderia. */
  flush(): void;
  stop(): void;
}

/**
 * Avisos al servidor con los dos bordes de la ventana:
 *
 * - al empezar: la primera actividad despues de una ventana sin avisos se
 *   manda en el momento;
 * - al terminar: si hubo actividad durante la ventana, se manda al
 *   cumplirse.
 *
 * Sin el aviso del final, el servidor podria quedar hasta una ventana atras
 * de la ultima actividad y cerrar la sesion antes que el navegador.
 */
export function createActivityReporter({
  send,
  onSent,
  windowMs = ACTIVITY_WINDOW_MS,
}: ActivityReporterOptions): ActivityReporter {
  let lastSentAt: number | null = null;
  // Hubo actividad despues del ultimo aviso.
  let pending = false;
  let windowTimer: ReturnType<typeof setTimeout> | null = null;

  function clearWindowTimer(): void {
    if (windowTimer === null) return;
    clearTimeout(windowTimer);
    windowTimer = null;
  }

  function startWindow(from: number): void {
    clearWindowTimer();
    windowTimer = setTimeout(endWindow, Math.max(0, from + windowMs - Date.now()));
  }

  function endWindow(): void {
    windowTimer = null;
    if (pending) sendNow();
  }

  function sendNow(): void {
    const at = Date.now();
    lastSentAt = at;
    pending = false;
    send().catch(() => {});
    startWindow(at);
    onSent?.(at);
  }

  return {
    report() {
      if (lastSentAt === null || Date.now() - lastSentAt >= windowMs) {
        sendNow();
        return true;
      }
      pending = true;
      return false;
    },

    sendNow,

    sentElsewhere(at) {
      if (lastSentAt !== null && at <= lastSentAt) return;
      // Ese aviso ya cubre la actividad de esta pestana hasta ahora: el
      // servidor guarda cuando llego, no cuando paso.
      lastSentAt = at;
      pending = false;
      startWindow(at);
    },

    flush() {
      if (pending) sendNow();
    },

    stop() {
      clearWindowTimer();
      pending = false;
    },
  };
}
