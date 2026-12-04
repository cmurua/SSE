// Actividad del usuario (ADR 0007): markActivity(), el canal entre pestanas
// y la politica de avisos al servidor. La cuenta que los usa se prueba en
// hooks/useIdleTimer.test.ts.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FakeBroadcastChannel } from "@/test/FakeBroadcastChannel";
import {
  ACTIVITY_WINDOW_MS,
  createActivityReporter,
  markActivity,
  onActivity,
  openSessionChannel,
  parseSessionMessage,
  SESSION_CHANNEL_NAME,
  type SessionMessage,
} from "./activity";

const SECOND = 1_000;
const T0 = new Date("2026-12-04T10:00:00Z").getTime();

describe("markActivity", () => {
  it("avisa a quien escucha, hasta que deja de escuchar", () => {
    const listener = vi.fn();
    const stop = onActivity(listener);

    markActivity();
    stop();
    markActivity();

    expect(listener).toHaveBeenCalledOnce();
  });

  it("sin nadie escuchando (sin sesion) no hace nada", () => {
    expect(() => markActivity()).not.toThrow();
  });
});

describe("canal entre pestanas", () => {
  beforeEach(() => {
    vi.stubGlobal("BroadcastChannel", FakeBroadcastChannel);
    FakeBroadcastChannel.reset();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('usa BroadcastChannel("sse-session")', () => {
    openSessionChannel();

    expect(SESSION_CHANNEL_NAME).toBe("sse-session");
    expect(FakeBroadcastChannel.channels.map((channel) => channel.name)).toEqual(["sse-session"]);
  });

  it("entrega los mensajes a las demas pestanas, no a la propia", () => {
    const a = openSessionChannel();
    const b = openSessionChannel();
    const toA = vi.fn();
    const toB = vi.fn();
    a?.listen(toA);
    b?.listen(toB);

    a?.post({ type: "activity", at: T0, sentAt: null });

    expect(toB).toHaveBeenCalledWith({ type: "activity", at: T0, sentAt: null });
    expect(toA).not.toHaveBeenCalled();
  });

  it("descarta lo que no respeta el formato (otra version del SPA)", () => {
    const listener = vi.fn();
    openSessionChannel()?.listen(listener);
    const raw = new FakeBroadcastChannel(SESSION_CHANNEL_NAME);

    raw.postMessage({ type: "activity", at: "ayer", sentAt: null });
    raw.postMessage({ type: "otro" });
    raw.postMessage("closed");
    raw.postMessage({ type: "closed" });

    expect(listener.mock.calls).toEqual([[{ type: "closed" }]]);
  });

  it("deja de escuchar", () => {
    const a = openSessionChannel();
    const listener = vi.fn();
    const stop = openSessionChannel()?.listen(listener);

    stop?.();
    a?.post({ type: "closed" });

    expect(listener).not.toHaveBeenCalled();
  });

  it("sin BroadcastChannel no hay canal", () => {
    vi.stubGlobal("BroadcastChannel", undefined);

    expect(openSessionChannel()).toBeNull();
  });

  it("el aviso de logout por inactividad sale por el canal de la pestana", async () => {
    vi.resetModules();
    const activity = await import("./activity");
    const listener = vi.fn();
    openSessionChannel()?.listen(listener);
    // Lo abre la cuenta de la pestana; el aviso tiene que salir por el mismo
    // canal, o le volveria a ella.
    const own = vi.fn();
    activity.sessionChannel()?.listen(own);

    activity.announceIdleLogout();

    expect(listener).toHaveBeenCalledWith({ type: "closed" });
    expect(own).not.toHaveBeenCalled();
  });
});

describe("parseSessionMessage", () => {
  it.each<SessionMessage>([
    { type: "activity", at: T0, sentAt: null },
    { type: "activity", at: T0, sentAt: T0 },
    { type: "warning", lastActivityAt: T0 },
    { type: "closed" },
  ])("acepta %j", (message) => {
    expect(parseSessionMessage(message)).toEqual(message);
  });

  it.each([
    null,
    "closed",
    { type: "activity", at: T0 },
    { type: "activity", at: Number.NaN, sentAt: null },
    { type: "warning" },
    { type: "logout" },
  ])("rechaza %j", (data) => {
    expect(parseSessionMessage(data)).toBeNull();
  });
});

describe("createActivityReporter", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(T0);
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  function reporter() {
    const sends: number[] = [];
    const onSent = vi.fn();
    const r = createActivityReporter({
      send: () => {
        sends.push(Date.now() - T0);
        return Promise.resolve();
      },
      onSent,
    });
    return { r, sends, onSent };
  }

  it("la ventana es de un minuto", () => {
    expect(ACTIVITY_WINDOW_MS).toBe(60 * SECOND);
  });

  it("avisa al empezar y al terminar la ventana, y cuenta cada envio", () => {
    const { r, sends, onSent } = reporter();

    expect(r.report()).toBe(true);
    vi.advanceTimersByTime(10 * SECOND);
    expect(r.report()).toBe(false);
    vi.advanceTimersByTime(50 * SECOND);

    expect(sends).toEqual([0, 60 * SECOND]);
    expect(onSent.mock.calls).toEqual([[T0], [T0 + 60 * SECOND]]);
  });

  it("sin actividad en la ventana no avisa al terminarla", () => {
    const { r, sends } = reporter();

    r.report();
    vi.advanceTimersByTime(5 * 60 * SECOND);

    expect(sends).toEqual([0]);
  });

  it("un envio de otra pestana cubre la actividad pendiente", () => {
    const { r, sends } = reporter();
    r.report();
    vi.advanceTimersByTime(20 * SECOND);
    r.report();

    r.sentElsewhere(T0 + 30 * SECOND);
    vi.advanceTimersByTime(5 * 60 * SECOND);

    expect(sends).toEqual([0]);
  });

  it("un envio de otra pestana mas viejo que el propio no mueve la ventana", () => {
    const { r, sends } = reporter();
    vi.advanceTimersByTime(30 * SECOND);
    r.report();

    r.sentElsewhere(T0);
    vi.advanceTimersByTime(20 * SECOND);
    r.report();
    vi.advanceTimersByTime(20 * SECOND);

    expect(sends).toEqual([30 * SECOND]);
  });

  it("flush() manda ya la actividad pendiente, y solo si la hay", () => {
    const { r, sends } = reporter();
    r.report();
    r.flush();
    expect(sends).toEqual([0]);

    vi.advanceTimersByTime(10 * SECOND);
    r.report();
    r.flush();
    vi.advanceTimersByTime(5 * 60 * SECOND);

    expect(sends).toEqual([0, 10 * SECOND]);
  });

  it("stop() cancela el aviso pendiente", () => {
    const { r, sends } = reporter();
    r.report();
    r.report();

    r.stop();
    vi.advanceTimersByTime(5 * 60 * SECOND);

    expect(sends).toEqual([0]);
  });
});
