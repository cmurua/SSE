// Cierre de sesion por inactividad del lado del navegador
// (docs/decisions/0007-inactividad-de-sesion.md). El que garantiza el limite
// es el servidor; el navegador lo hace visible: avisa antes, cierra a tiempo
// (tambien la sesion de CAS) y le cuenta al servidor la actividad.
//
// - createIdleTimer(): la cuenta, el aviso y la sincronizacion entre
//   pestanas. Sin React ni DOM, para probarla con timers simulados (el
//   proyecto no tiene jsdom).
// - listenForActivity(): conecta la cuenta con los eventos de la pagina.
// - useIdleTimer(): las dos cosas, mientras haya sesion.
//
// La cuenta usa la hora real (Date.now()) y no cuenta ticks: el navegador
// frena los timers de las pestanas ocultas. El timer solo sirve para volver
// a mirar la hora a tiempo.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { notifySessionExpired, setIdleOverdue } from "@/services/api/session";
import { authApi } from "../services/authApi";
import {
  createActivityReporter,
  onActivity,
  sessionChannel,
  type SessionChannel,
  type SessionMessage,
} from "../services/activity";

/** El aviso aparece este tiempo antes del cierre. Relativo al cierre y no "a
 *  los 4 minutos", para que siga valiendo si cambia SESSION_IDLE_MINUTES. */
export const WARN_BEFORE_MS = 60_000;

/** Eventos de interaccion que cuentan como actividad (ADR 0007). */
export const INTERACTION_EVENTS = [
  "pointerdown",
  "pointermove",
  "keydown",
  "wheel",
  "scroll",
  "touchstart",
] as const;

/** Como mucho un mensaje `activity` por este tiempo a las demas pestanas
 *  (salvo los que avisan un envio al servidor). `pointermove` llega decenas
 *  de veces por segundo: sin el tope seria un mensaje por cada uno. Las
 *  demas pestanas quedan, como mucho, este tiempo atras. */
export const ACTIVITY_BROADCAST_MS = 1_000;

/** Se vuelve a mirar la hora al menos con esta frecuencia, aunque falte mas
 *  para el aviso. Por dos motivos: setTimeout se desborda pasados ~24 dias
 *  (un SESSION_IDLE_MINUTES enorme lo haria correr en el acto, en loop), y
 *  durante una suspension de la PC el timer deja de avanzar (al volver le
 *  falta lo mismo que antes, aunque haya pasado una hora). */
export const MAX_CHECK_DELAY_MS = 60_000;

export interface IdleState {
  /** El aviso previo esta activo. */
  warning: boolean;
  /** Cuando se cierra la sesion (epoch ms), mientras el aviso esta activo:
   *  para la cuenta regresiva del dialogo (tarea 4.4). */
  closesAt: number | null;
}

export const NO_WARNING: IdleState = { warning: false, closesAt: null };

export interface IdleTimerOptions {
  /** Tiempo sin actividad tras el que se cierra la sesion. */
  timeoutMs: number;
  /** Cuanto antes del cierre aparece el aviso. */
  warnBeforeMs: number;
  /** El canal entre pestanas. null: esta pestana cuenta sola. */
  channel: SessionChannel | null;
  /** POST /auth/activity. */
  sendActivity: () => Promise<unknown>;
  onChange: (state: IdleState) => void;
  /** Se cumplio el tiempo en esta pestana: hay que hacer el logout por
   *  inactividad. */
  onIdle: () => void;
  /** Otra pestana ya hizo ese logout. */
  onClosedElsewhere: () => void;
}

export interface IdleTimer {
  /** Actividad del usuario: un evento de interaccion o mirar Tiempo Real en
   *  vivo. Con el aviso activo no cuenta. */
  activity(): void;
  /** "Seguir conectado": cierra el aviso y avisa al servidor en el momento. */
  stayConnected(): void;
  /** Vuelve a mirar la hora (p. ej. al volver la pestana a la vista). */
  check(): void;
  /** Avisa ya al servidor la actividad que este pendiente (al cerrar la
   *  pestana: el aviso del final de la ventana se perderia). */
  flush(): void;
  /** Si ya paso el tiempo desde la ultima actividad, aunque el timer no
   *  haya llegado a correr. */
  overdue(): boolean;
  /** Deja de contar, sin cerrar nada (la sesion termino por otro lado). */
  stop(): void;
  readonly state: IdleState;
}

export function createIdleTimer(options: IdleTimerOptions): IdleTimer {
  const { timeoutMs, warnBeforeMs, channel } = options;
  const warnAfterMs = timeoutMs - warnBeforeMs;

  // La cuenta arranca al abrir la pagina.
  let lastActivityAt = Date.now();
  let lastBroadcastAt = Number.NEGATIVE_INFINITY;
  let state = NO_WARNING;
  let timer: ReturnType<typeof setTimeout> | null = null;
  let stopped = false;

  const reporter = createActivityReporter({
    send: options.sendActivity,
    // Cada envio se cuenta a las demas pestanas: la ventana es comun.
    onSent: (sentAt) => broadcastActivity(sentAt),
  });
  const stopListening = channel?.listen(receive) ?? (() => {});

  function broadcastActivity(sentAt: number | null): void {
    lastBroadcastAt = Date.now();
    channel?.post({ type: "activity", at: lastActivityAt, sentAt });
  }

  function setState(next: IdleState): void {
    if (next.warning === state.warning && next.closesAt === state.closesAt) return;
    state = next;
    options.onChange(next);
  }

  function clearTimer(): void {
    if (timer === null) return;
    clearTimeout(timer);
    timer = null;
  }

  function stop(): void {
    stopped = true;
    clearTimer();
    reporter.stop();
    stopListening();
  }

  /** Mira la hora y actualiza el aviso; vuelve a mirar cuando toca. Con
   *  `announce`, si el aviso aparece se lo cuenta a las demas pestanas (no
   *  si aparece por un mensaje de otra). */
  function evaluate(announce: boolean): void {
    if (stopped) return;
    clearTimer();
    const now = Date.now();
    const closesAt = lastActivityAt + timeoutMs;
    if (now >= closesAt) {
      stop();
      options.onIdle();
      return;
    }
    const warning = now >= closesAt - warnBeforeMs;
    if (warning && !state.warning && announce) {
      channel?.post({ type: "warning", lastActivityAt });
    }
    setState(warning ? { warning: true, closesAt } : NO_WARNING);
    const next = warning ? closesAt : closesAt - warnBeforeMs;
    timer = setTimeout(() => evaluate(true), Math.min(next - now, MAX_CHECK_DELAY_MS));
  }

  function receive(message: SessionMessage): void {
    if (stopped) return;
    switch (message.type) {
      case "activity":
        lastActivityAt = Math.max(lastActivityAt, message.at);
        if (message.sentAt !== null) reporter.sentElsewhere(message.sentAt);
        evaluate(false);
        return;
      case "warning":
        // Se alinea con la pestana que mostro el aviso, salvo que esta sepa
        // de actividad mas nueva (mas alla de lo que puede ir atrasada por
        // ACTIVITY_BROADCAST_MS): esa actividad ya va en camino a la otra y
        // le va a cerrar el aviso.
        if (message.lastActivityAt >= lastActivityAt - ACTIVITY_BROADCAST_MS) {
          lastActivityAt = message.lastActivityAt;
          evaluate(false);
        }
        return;
      case "closed":
        stop();
        options.onClosedElsewhere();
        return;
    }
  }

  evaluate(true);

  return {
    activity() {
      if (stopped) return;
      const now = Date.now();
      // Con el aviso activo, solo "Seguir conectado" cuenta: el movimiento
      // para llegar al boton no tiene que cerrarlo. Se mira la hora y no
      // `state`: tras una suspension de la PC el timer pudo no haber
      // corrido, y el primer movimiento no puede revivir la sesion.
      if (now - lastActivityAt >= warnAfterMs) {
        evaluate(true);
        return;
      }
      lastActivityAt = now;
      const sent = reporter.report();
      if (!sent && now - lastBroadcastAt >= ACTIVITY_BROADCAST_MS) broadcastActivity(null);
      // No hace falta reprogramar el timer: cuando corra, va a ver la
      // actividad nueva y volver a programarse.
    },

    stayConnected() {
      if (stopped) return;
      if (Date.now() - lastActivityAt >= timeoutMs) {
        // Llego tarde: el tiempo ya se cumplio.
        evaluate(true);
        return;
      }
      lastActivityAt = Date.now();
      reporter.sendNow();
      evaluate(true);
    },

    check() {
      evaluate(true);
    },

    flush() {
      if (!stopped) reporter.flush();
    },

    overdue() {
      return Date.now() - lastActivityAt >= timeoutMs;
    },

    stop,

    get state() {
      return state;
    },
  };
}

/** La cuenta de esta pestana, conectada a la sesion: el canal entre
 *  pestanas, POST /auth/activity y, al terminar, notifySessionExpired(), que
 *  hace el logout por inactividad o va al login si lo hizo otra pestana
 *  (authSession.ts). */
export function startSessionIdleTimer(
  timeoutMs: number,
  warnBeforeMs: number,
  onChange: (state: IdleState) => void,
): IdleTimer {
  const timer = createIdleTimer({
    timeoutMs,
    warnBeforeMs,
    channel: sessionChannel(),
    sendActivity: authApi.activity,
    onChange,
    onIdle: () => notifySessionExpired("idle"),
    onClosedElsewhere: () => notifySessionExpired("idle_elsewhere"),
  });
  // Un 418 o 1008 comun con la cuenta ya cumplida tambien es inactividad
  // (ver notifySessionExpired()).
  setIdleOverdue(() => timer.overdue());
  return timer;
}

/** Conecta la cuenta con la pagina: los eventos de interaccion de `page`
 *  (window), markActivity() (Tiempo Real en vivo), `visibilitychange` de
 *  `visibility` (document) y `pagehide` (se cierra o recarga la pestana).
 *  Devuelve la funcion para desconectarla. */
export function listenForActivity(
  timer: Pick<IdleTimer, "activity" | "check" | "flush">,
  page: EventTarget,
  visibility: EventTarget,
): () => void {
  const onInteraction = () => timer.activity();
  const onVisibilityChange = () => timer.check();
  const onPageHide = () => timer.flush();
  // En captura: `scroll` no burbujea, y asi llegan tambien los de los
  // elementos con scroll propio. Pasivo: no se cancela nada.
  const listenerOptions: AddEventListenerOptions = { capture: true, passive: true };

  for (const type of INTERACTION_EVENTS) {
    page.addEventListener(type, onInteraction, listenerOptions);
  }
  visibility.addEventListener("visibilitychange", onVisibilityChange);
  page.addEventListener("pagehide", onPageHide);
  const stopLiveViewing = onActivity(onInteraction);

  return () => {
    for (const type of INTERACTION_EVENTS) {
      page.removeEventListener(type, onInteraction, listenerOptions);
    }
    visibility.removeEventListener("visibilitychange", onVisibilityChange);
    page.removeEventListener("pagehide", onPageHide);
    stopLiveViewing();
  };
}

export interface IdleTimerControls extends IdleState {
  /** "Seguir conectado". No hace nada sin sesion. */
  stayConnected: () => void;
}

/**
 * Cierre por inactividad mientras haya sesion.
 *
 * @param timeoutMs `idle_timeout_seconds` de GET /auth/me, en ms. null sin
 *   sesion: no cuenta nada.
 * @param warnBeforeMs cuanto antes del cierre aparece el aviso.
 *
 * Al cumplirse el tiempo, o si otra pestana cerro la sesion, avisa por
 * notifySessionExpired(): AuthProvider decide adonde ir.
 */
export function useIdleTimer(
  timeoutMs: number | null,
  warnBeforeMs: number = WARN_BEFORE_MS,
): IdleTimerControls {
  const [state, setState] = useState<IdleState>(NO_WARNING);
  const timerRef = useRef<IdleTimer | null>(null);

  useEffect(() => {
    if (timeoutMs === null) return undefined;
    const timer = startSessionIdleTimer(timeoutMs, warnBeforeMs, setState);
    timerRef.current = timer;
    const stopListening = listenForActivity(timer, window, document);
    return () => {
      stopListening();
      timer.stop();
      setIdleOverdue(null);
      timerRef.current = null;
    };
  }, [timeoutMs, warnBeforeMs]);

  const stayConnected = useCallback(() => timerRef.current?.stayConnected(), []);
  // Sin sesion no hay aviso, aunque haya quedado el estado de una anterior.
  const warning = timeoutMs !== null && state.warning;
  const closesAt = warning ? state.closesAt : null;

  return useMemo(() => ({ warning, closesAt, stayConnected }), [warning, closesAt, stayConnected]);
}
