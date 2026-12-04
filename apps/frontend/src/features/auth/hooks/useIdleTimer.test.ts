// La cuenta del cierre por inactividad (ADR 0007), con timers simulados. Se
// prueba createIdleTimer() y no el hook: el proyecto no tiene jsdom. Cada
// "pestana" es una cuenta con su propio canal; la pagina y el document son
// EventTarget, a los que se les disparan los eventos a mano.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { countsAsLiveViewing } from "@/features/realtime/services/realtimePage";
import { FakeBroadcastChannel } from "@/test/FakeBroadcastChannel";
import { markActivity, openSessionChannel, type SessionChannel } from "../services/activity";
import {
  createIdleTimer,
  INTERACTION_EVENTS,
  listenForActivity,
  MAX_CHECK_DELAY_MS,
  type IdleState,
} from "./useIdleTimer";

const SECOND = 1_000;
const MINUTE = 60 * SECOND;
const TIMEOUT = 5 * MINUTE;
const WARN_BEFORE = MINUTE;
const T0 = new Date("2026-12-04T10:00:00Z").getTime();

/** Tiempo desde el inicio del test. */
function elapsed(): number {
  return Date.now() - T0;
}

// Lo que hay que desmontar al terminar cada test: sin esto, los listeners de
// markActivity() de un test seguirian vivos en el siguiente.
const cleanups: Array<() => void> = [];

interface Tab {
  timer: ReturnType<typeof createIdleTimer>;
  page: EventTarget;
  visibility: EventTarget;
  /** Instantes (desde el inicio del test) de cada POST /auth/activity. */
  sends: number[];
  states: IdleState[];
  onIdle: ReturnType<typeof vi.fn>;
  onClosedElsewhere: ReturnType<typeof vi.fn>;
  interact(type?: string): void;
}

function openTab(
  channel: SessionChannel | null = openSessionChannel(),
  timeoutMs = TIMEOUT,
): Tab {
  const page = new EventTarget();
  const visibility = new EventTarget();
  const sends: number[] = [];
  const states: IdleState[] = [];
  const onIdle = vi.fn();
  const onClosedElsewhere = vi.fn();
  const timer = createIdleTimer({
    timeoutMs,
    warnBeforeMs: WARN_BEFORE,
    channel,
    sendActivity: () => {
      sends.push(elapsed());
      return Promise.resolve();
    },
    onChange: (state) => states.push(state),
    onIdle,
    onClosedElsewhere,
  });
  const stopListening = listenForActivity(timer, page, visibility);
  cleanups.push(() => {
    stopListening();
    timer.stop();
  });
  return {
    timer,
    page,
    visibility,
    sends,
    states,
    onIdle,
    onClosedElsewhere,
    interact: (type = "pointermove") => page.dispatchEvent(new Event(type)),
  };
}

/** Tiempo Real: lo que hace la pantalla con cada muestra (una por segundo). */
function watchRealtime(visibility: DocumentVisibilityState): void {
  const id = setInterval(() => {
    if (countsAsLiveViewing({ visibility, screen: "available", freshness: "live" })) {
      markActivity();
    }
  }, SECOND);
  cleanups.push(() => clearInterval(id));
}

describe("createIdleTimer", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(T0);
    vi.stubGlobal("BroadcastChannel", FakeBroadcastChannel);
    FakeBroadcastChannel.reset();
  });

  afterEach(() => {
    for (const cleanup of cleanups.splice(0)) cleanup();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  describe("la cuenta", () => {
    it("cierra a los 5 min sin eventos", () => {
      const tab = openTab();

      vi.advanceTimersByTime(TIMEOUT - 1);
      expect(tab.onIdle).not.toHaveBeenCalled();

      vi.advanceTimersByTime(1);
      expect(tab.onIdle).toHaveBeenCalledOnce();
      expect(tab.sends).toEqual([]);
    });

    it("el aviso aparece 60 s antes del cierre, con la hora del cierre", () => {
      const tab = openTab();

      vi.advanceTimersByTime(4 * MINUTE - 1);
      expect(tab.timer.state.warning).toBe(false);

      vi.advanceTimersByTime(1);
      expect(tab.timer.state).toEqual({ warning: true, closesAt: T0 + TIMEOUT });
      expect(tab.states).toEqual([{ warning: true, closesAt: T0 + TIMEOUT }]);
    });

    it.each(INTERACTION_EVENTS)("un %s reinicia la cuenta", (type) => {
      const tab = openTab();

      vi.advanceTimersByTime(3 * MINUTE);
      tab.interact(type);
      vi.advanceTimersByTime(TIMEOUT - 1);
      expect(tab.onIdle).not.toHaveBeenCalled();

      vi.advanceTimersByTime(1);
      expect(tab.onIdle).toHaveBeenCalledOnce();
    });

    it("otros eventos no cuentan", () => {
      const tab = openTab();

      vi.advanceTimersByTime(3 * MINUTE);
      tab.interact("focus");
      vi.advanceTimersByTime(2 * MINUTE);

      expect(tab.onIdle).toHaveBeenCalledOnce();
    });

    it("con el aviso activo, un evento de interaccion no reinicia la cuenta", () => {
      const tab = openTab();

      vi.advanceTimersByTime(4 * MINUTE);
      expect(tab.timer.state.warning).toBe(true);
      // El movimiento para llegar al boton.
      tab.interact("pointermove");
      tab.interact("pointerdown");
      expect(tab.timer.state.warning).toBe(true);

      vi.advanceTimersByTime(MINUTE);
      expect(tab.onIdle).toHaveBeenCalledOnce();
      expect(tab.sends).toEqual([]);
    });

    it("con el aviso activo, stayConnected() lo cierra, reinicia la cuenta y avisa en el momento", () => {
      const tab = openTab();

      vi.advanceTimersByTime(4 * MINUTE + 30 * SECOND);
      tab.timer.stayConnected();

      expect(tab.timer.state).toEqual({ warning: false, closesAt: null });
      expect(tab.sends).toEqual([4 * MINUTE + 30 * SECOND]);
      vi.advanceTimersByTime(TIMEOUT - 1);
      expect(tab.onIdle).not.toHaveBeenCalled();
      vi.advanceTimersByTime(1);
      expect(tab.onIdle).toHaveBeenCalledOnce();
    });

    it("una pestana oculta que vuelve despues del limite cierra en el acto", () => {
      const tab = openTab();

      // Pestana oculta: el navegador frena sus timers y no llegan a correr.
      vi.setSystemTime(T0 + TIMEOUT + 2 * MINUTE);
      expect(tab.onIdle).not.toHaveBeenCalled();

      tab.visibility.dispatchEvent(new Event("visibilitychange"));
      expect(tab.onIdle).toHaveBeenCalledOnce();
    });

    it("al volver de una suspension, el primer movimiento no revive la sesion", () => {
      const tab = openTab();

      // PC suspendida con la pestana visible: no hay visibilitychange.
      vi.setSystemTime(T0 + TIMEOUT + 10 * MINUTE);
      tab.interact("pointermove");

      expect(tab.onIdle).toHaveBeenCalledOnce();
      expect(tab.sends).toEqual([]);
    });

    it("tras una suspension, el timer vuelve a mirar la hora en menos de un minuto", () => {
      const tab = openTab();

      // Durante la suspension el reloj avanza pero el timer no: al volver,
      // al timer le falta lo mismo que antes de suspender.
      vi.setSystemTime(T0 + TIMEOUT + 10 * MINUTE);
      vi.advanceTimersByTime(MAX_CHECK_DELAY_MS - 1);
      expect(tab.onIdle).not.toHaveBeenCalled();

      vi.advanceTimersByTime(1);
      expect(tab.onIdle).toHaveBeenCalledOnce();
    });

    it("overdue() dice si ya paso el tiempo, aunque el timer no haya corrido", () => {
      const tab = openTab();

      vi.setSystemTime(T0 + TIMEOUT - 1);
      expect(tab.timer.overdue()).toBe(false);
      vi.setSystemTime(T0 + TIMEOUT);
      expect(tab.timer.overdue()).toBe(true);
    });

    it("con un tiempo enorme no se desborda setTimeout (no corre en loop)", () => {
      // Los timers simulados no reproducen el desborde: se mira la demora
      // que se pide. El navegador corre en el acto una mayor a 2^31 - 1 ms.
      const setTimeoutSpy = vi.spyOn(globalThis, "setTimeout");
      // 60 dias: mas de lo que admite setTimeout (~24,8 dias).
      const tab = openTab(null, 60 * 24 * 60 * MINUTE);

      vi.advanceTimersByTime(10 * MINUTE);

      const delays = setTimeoutSpy.mock.calls.map(([, delay]) => delay ?? 0);
      expect(Math.max(...delays)).toBeLessThanOrEqual(2 ** 31 - 1);
      expect(tab.onIdle).not.toHaveBeenCalled();
      expect(vi.getTimerCount()).toBe(1);
    });

    it("despues de cerrar no cuenta nada mas", () => {
      const tab = openTab();
      vi.advanceTimersByTime(TIMEOUT);

      tab.interact();
      tab.timer.stayConnected();
      vi.advanceTimersByTime(TIMEOUT);

      expect(tab.onIdle).toHaveBeenCalledOnce();
      expect(tab.sends).toEqual([]);
    });

    it("stop() deja de contar sin cerrar", () => {
      const tab = openTab();

      tab.timer.stop();
      vi.advanceTimersByTime(2 * TIMEOUT);

      expect(tab.onIdle).not.toHaveBeenCalled();
    });
  });

  describe("Tiempo Real (D1)", () => {
    it("visible y con muestras llegando, no cierra", () => {
      const tab = openTab();
      watchRealtime("visible");

      vi.advanceTimersByTime(20 * MINUTE);

      expect(tab.onIdle).not.toHaveBeenCalled();
      expect(tab.timer.state.warning).toBe(false);
      // Y el servidor se entera, uno por minuto: si no, cerraria la sesion
      // por su lado. La primera muestra llega al segundo.
      expect(tab.sends).toHaveLength(20);
      expect(tab.sends[0]).toBe(SECOND);
    });

    it("con la pestana oculta, cierra", () => {
      const tab = openTab();
      watchRealtime("hidden");

      vi.advanceTimersByTime(TIMEOUT);

      expect(tab.onIdle).toHaveBeenCalledOnce();
      expect(tab.sends).toEqual([]);
    });

    it("con el aviso activo, las muestras no lo cierran", () => {
      const tab = openTab();
      vi.advanceTimersByTime(4 * MINUTE);

      // Arranca una operacion con el aviso en pantalla.
      watchRealtime("visible");
      vi.advanceTimersByTime(MINUTE);

      expect(tab.onIdle).toHaveBeenCalledOnce();
    });
  });

  describe("envios a POST /auth/activity", () => {
    it("actividad continua durante 3 minutos manda uno por minuto", () => {
      const tab = openTab();

      for (let second = 0; second < 180; second++) {
        tab.interact();
        vi.advanceTimersByTime(SECOND);
      }
      // El ultimo, al terminar la ventana de la actividad del minuto 2.
      vi.advanceTimersByTime(2 * MINUTE);

      expect(tab.sends).toEqual([0, MINUTE, 2 * MINUTE, 3 * MINUTE]);
    });

    it("actividad en el segundo 0 y en el 59 manda dos: al empezar y al terminar la ventana", () => {
      const tab = openTab();

      tab.interact();
      vi.advanceTimersByTime(59 * SECOND);
      tab.interact();
      expect(tab.sends).toEqual([0]);

      vi.advanceTimersByTime(SECOND);
      expect(tab.sends).toEqual([0, MINUTE]);

      vi.advanceTimersByTime(3 * MINUTE);
      expect(tab.sends).toEqual([0, MINUTE]);
    });

    it("la primera actividad despues de una ventana sin envios se manda en el momento", () => {
      const tab = openTab();

      tab.interact();
      vi.advanceTimersByTime(2 * MINUTE);
      tab.interact();

      expect(tab.sends).toEqual([0, 2 * MINUTE]);
    });

    it("stayConnected() manda sin esperar la ventana", () => {
      const tab = openTab();

      tab.interact();
      vi.advanceTimersByTime(10 * SECOND);
      tab.timer.stayConnected();

      expect(tab.sends).toEqual([0, 10 * SECOND]);
    });

    it("un envio en otra pestana corre la ventana", () => {
      const a = openTab();
      const b = openTab();

      a.interact();
      vi.advanceTimersByTime(30 * SECOND);
      // La ventana empezo con el envio de A: B no manda en el momento.
      b.interact();
      expect(b.sends).toEqual([]);

      vi.advanceTimersByTime(30 * SECOND);
      expect(a.sends).toEqual([0]);
      expect(b.sends).toEqual([MINUTE]);

      // Y ahora la ventana corre desde el envio de B.
      vi.advanceTimersByTime(30 * SECOND);
      a.interact();
      expect(a.sends).toEqual([0]);
      vi.advanceTimersByTime(30 * SECOND);
      expect(a.sends).toEqual([0, 2 * MINUTE]);
    });

    it("al cerrar la pestana (pagehide) manda en el momento la actividad pendiente", () => {
      const tab = openTab();
      tab.interact();
      vi.advanceTimersByTime(20 * SECOND);
      tab.interact();

      tab.page.dispatchEvent(new Event("pagehide"));

      expect(tab.sends).toEqual([0, 20 * SECOND]);
      // Y no se repite al terminar la ventana.
      vi.advanceTimersByTime(2 * MINUTE);
      expect(tab.sends).toEqual([0, 20 * SECOND]);
    });

    it("al cerrar la pestana sin actividad pendiente no manda nada", () => {
      const tab = openTab();
      tab.interact();
      vi.advanceTimersByTime(20 * SECOND);

      tab.page.dispatchEvent(new Event("pagehide"));

      expect(tab.sends).toEqual([0]);
    });

    it("un envio que falla no rompe la cuenta", () => {
      const onIdle = vi.fn();
      const timer = createIdleTimer({
        timeoutMs: TIMEOUT,
        warnBeforeMs: WARN_BEFORE,
        channel: null,
        sendActivity: () => Promise.reject(new TypeError("Failed to fetch")),
        onChange: () => {},
        onIdle,
        onClosedElsewhere: () => {},
      });
      cleanups.push(() => timer.stop());

      timer.activity();
      vi.advanceTimersByTime(TIMEOUT);

      expect(onIdle).toHaveBeenCalledOnce();
    });
  });

  describe("varias pestanas", () => {
    it("la actividad en otra pestana reinicia la cuenta", () => {
      const a = openTab();
      const b = openTab();

      vi.advanceTimersByTime(3 * MINUTE);
      a.interact();
      vi.advanceTimersByTime(TIMEOUT - 1);

      expect(a.onIdle).not.toHaveBeenCalled();
      expect(b.onIdle).not.toHaveBeenCalled();
      vi.advanceTimersByTime(1);
      expect(a.onIdle).toHaveBeenCalledOnce();
    });

    it("el aviso aparece en todas a la vez, y stayConnected() en una lo cierra en todas", () => {
      const a = openTab();
      vi.advanceTimersByTime(SECOND);
      // B se abrio despues, pero A le cuenta su actividad.
      const b = openTab();
      a.interact();

      vi.advanceTimersByTime(4 * MINUTE);
      expect(a.timer.state.warning).toBe(true);
      expect(b.timer.state).toEqual(a.timer.state);

      b.timer.stayConnected();
      expect(a.timer.state.warning).toBe(false);
      expect(b.timer.state.warning).toBe(false);
      // Un solo envio: el de B. A lo recibe por el canal.
      expect(b.sends).toEqual([4 * MINUTE + SECOND]);
      expect(a.sends).toEqual([SECOND]);
    });

    it("una pestana que recibe el aviso de otra se alinea con ella", () => {
      const other = openSessionChannel();
      const tab = openTab();
      // Esta pestana sabe de una actividad medio segundo mas nueva que la
      // otra: entre pestanas va como mucho un mensaje por segundo.
      vi.advanceTimersByTime(SECOND / 2);
      tab.interact();
      vi.advanceTimersByTime(4 * MINUTE - SECOND / 2);
      expect(tab.timer.state.warning).toBe(false);

      other?.post({ type: "warning", lastActivityAt: T0 });

      expect(tab.timer.state).toEqual({ warning: true, closesAt: T0 + TIMEOUT });
    });

    it("el aviso de una pestana que no se entero de actividad mas nueva no aparece", () => {
      const other = openSessionChannel();
      const tab = openTab();

      vi.advanceTimersByTime(3 * MINUTE);
      tab.interact();
      vi.advanceTimersByTime(MINUTE);
      other?.post({ type: "warning", lastActivityAt: T0 });

      expect(tab.timer.state.warning).toBe(false);
    });

    it("el mensaje de cierre de otra pestana termina la cuenta sin hacer otro logout", () => {
      const other = openSessionChannel();
      const tab = openTab();

      vi.advanceTimersByTime(2 * MINUTE);
      other?.post({ type: "closed" });

      expect(tab.onClosedElsewhere).toHaveBeenCalledOnce();
      vi.advanceTimersByTime(2 * TIMEOUT);
      expect(tab.onIdle).not.toHaveBeenCalled();
    });

    it("sin BroadcastChannel cuenta sola", () => {
      vi.stubGlobal("BroadcastChannel", undefined);
      expect(openSessionChannel()).toBeNull();

      const tab = openTab(null);
      tab.interact();
      vi.advanceTimersByTime(TIMEOUT);

      expect(tab.onIdle).toHaveBeenCalledOnce();
      expect(tab.sends).toEqual([0]);
    });
  });
});
