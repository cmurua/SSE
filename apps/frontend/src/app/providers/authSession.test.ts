// Logica de AuthProvider (authSession.ts). Se prueba sin montar el provider:
// el proyecto no tiene jsdom, y renderizar a HTML no ejecuta los efectos.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FakeWebSocket } from "@/services/websocket/testing/FakeWebSocket";
import { FakeBroadcastChannel } from "@/test/FakeBroadcastChannel";
import { WS_CLOSE_CODES, WS_TOPICS } from "@/services/websocket/topics";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const fetchMock = vi.fn<(url: string, init: RequestInit) => Promise<Response>>();
const assign = vi.fn<(url: string) => void>();
const reload = vi.fn<() => void>();

// session.ts guarda en el modulo si la pagina ya se esta yendo: cada test
// carga los modulos de cero.
async function load() {
  vi.resetModules();
  const auth = await import("./authSession");
  const session = await import("@/services/api/session");
  const { httpClient } = await import("@/services/api/httpClient");
  const { createWsClient } = await import("@/services/websocket/wsClient");
  const { startSessionIdleTimer } = await import("@/features/auth/hooks/useIdleTimer");
  return { ...auth, ...session, httpClient, createWsClient, startSessionIdleTimer };
}

/** Lo que reciben las demas pestanas por BroadcastChannel("sse-session"). */
function otherTabs() {
  const received: unknown[] = [];
  new FakeBroadcastChannel("sse-session").addEventListener("message", (event) => {
    received.push((event as MessageEvent).data);
  });
  return received;
}

const IDLE_LOGOUT = "/api/v1/auth/logout?reason=idle";

describe("authSession", () => {
  beforeEach(() => {
    fetchMock.mockReset();
    assign.mockReset();
    reload.mockReset();
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("WebSocket", FakeWebSocket);
    FakeWebSocket.reset();
    vi.stubGlobal("BroadcastChannel", FakeBroadcastChannel);
    FakeBroadcastChannel.reset();
    vi.stubGlobal("window", {
      location: {
        protocol: "http:",
        host: "localhost:5173",
        pathname: "/historicals/OP-1",
        search: "?page=2",
        assign,
        reload,
      },
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("me 200 -> authenticated, con el usuario en camelCase y el tiempo de inactividad", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        id: "u-1",
        names: "Ana",
        last_names: null,
        full_name: "Ana",
        idle_timeout_seconds: 300,
      }),
    );
    const m = await load();

    const state = await m.loadSession();

    expect(state).toEqual({
      status: "authenticated",
      user: { id: "u-1", names: "Ana", lastNames: null, fullName: "Ana" },
      idleTimeoutMs: 300_000,
      error: null,
    });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/auth/me");
  });

  it("me sin un idle_timeout_seconds valido -> authenticated sin cuenta de inactividad", async () => {
    for (const idle of [undefined, null, 0, -5, "300"]) {
      fetchMock.mockResolvedValueOnce(
        jsonResponse({ id: "u-1", names: null, last_names: null, full_name: "Ana", idle_timeout_seconds: idle }),
      );
      const m = await load();

      await expect(m.loadSession()).resolves.toMatchObject({
        status: "authenticated",
        idleTimeoutMs: null,
      });
    }
  });

  it("me 418 -> anonymous, sin error y sin redirigir", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "Sesión inexistente o vencida" }, 418));
    const m = await load();

    const state = await m.loadSession();

    expect(state).toEqual({ status: "anonymous", user: null, idleTimeoutMs: null, error: null });
    expect(assign).not.toHaveBeenCalled();
  });

  it("otro error -> anonymous, con el error para mostrar", async () => {
    fetchMock.mockResolvedValueOnce(new Response("Bad Gateway", { status: 502 }));
    const m = await load();

    const state = await m.loadSession();

    expect(state.status).toBe("anonymous");
    expect(state.error).toMatchObject({ status: 502 });
  });

  it("un backend que no responde tambien es anonymous con error", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    const m = await load();

    const state = await m.loadSession();

    expect(state.status).toBe("anonymous");
    expect(state.error).toBeInstanceOf(TypeError);
  });

  it("un /auth/me abortado (doble montaje de StrictMode) no rompe ni redirige", async () => {
    fetchMock.mockImplementationOnce((_url, init) => {
      return new Promise((_resolve, reject) => {
        init.signal?.addEventListener("abort", () =>
          reject(new DOMException("The operation was aborted.", "AbortError")),
        );
      });
    });
    const m = await load();
    const controller = new AbortController();

    const pending = m.loadSession(controller.signal);
    controller.abort();

    // AuthProvider descarta este resultado porque la senal quedo abortada.
    await expect(pending).resolves.toMatchObject({ status: "anonymous" });
    expect(assign).not.toHaveBeenCalled();
  });

  it("login navega al login del backend con la ruta de vuelta", async () => {
    const m = await load();

    m.login("/realtime?x=1");

    expect(assign).toHaveBeenCalledWith("/api/v1/auth/login?to=%2Frealtime%3Fx%3D1");
  });

  it("login sin ruta vuelve al inicio", async () => {
    const m = await load();

    m.login();

    expect(assign).toHaveBeenCalledWith("/api/v1/auth/login?to=%2F");
  });

  it("logout navega al logout del backend", async () => {
    const m = await load();
    const received = otherTabs();

    m.logout();

    expect(assign).toHaveBeenCalledWith("/api/v1/auth/logout");
    // El logout manual no se avisa: las demas pestanas se enteran por el
    // 1008 o el 418, como de cualquier vencimiento.
    expect(received).toEqual([]);
  });

  it('logout("idle") avisa a las demas pestanas y navega al logout con reason=idle', async () => {
    const m = await load();
    const received = otherTabs();

    m.logout("idle");

    expect(received).toEqual([{ type: "closed" }]);
    expect(assign).toHaveBeenCalledWith(IDLE_LOGOUT);
  });

  it("con sesion, el aviso de sesion vencida lleva al login con la ruta actual", async () => {
    const m = await load();
    m.watchSessionExpiry("authenticated");

    m.notifySessionExpired();
    m.notifySessionExpired();

    expect(assign).toHaveBeenCalledOnce();
    expect(assign).toHaveBeenCalledWith(
      "/login?error=session_expired&to=%2Fhistoricals%2FOP-1%3Fpage%3D2",
    );
  });

  // De punta a punta, sin mocks entre medio: lo que manda al login es la
  // respuesta del backend, no una llamada directa a notifySessionExpired.
  it("con sesion, un 418 de REST lleva al login con la ruta actual", async () => {
    const m = await load();
    m.watchSessionExpiry("authenticated");
    fetchMock.mockResolvedValue(jsonResponse({ detail: "Sesion inexistente o vencida" }, 418));

    await expect(m.httpClient.get("/reactor-state")).rejects.toMatchObject({ status: 418 });

    expect(assign).toHaveBeenCalledWith(
      "/login?error=session_expired&to=%2Fhistoricals%2FOP-1%3Fpage%3D2",
    );
  });

  it("con sesion, un cierre 1008 del WebSocket lleva al login con la ruta actual", async () => {
    const m = await load();
    m.watchSessionExpiry("authenticated");
    const client = m.createWsClient(WS_TOPICS.REACTOR_STATE, { onEvent: () => {} });
    client.connect();
    FakeWebSocket.last().serverOpen();

    // Logout desde otra pestana o Single Logout desde CAS.
    FakeWebSocket.last().serverClose(WS_CLOSE_CODES.POLICY_VIOLATION);

    expect(assign).toHaveBeenCalledOnce();
    expect(assign).toHaveBeenCalledWith(
      "/login?error=session_expired&to=%2Fhistoricals%2FOP-1%3Fpage%3D2",
    );
  });

  describe("cierre por inactividad", () => {
    it("un 418 session_idle hace el logout por inactividad (cierra tambien CAS)", async () => {
      const m = await load();
      const received = otherTabs();
      m.watchSessionExpiry("authenticated");
      fetchMock.mockResolvedValue(
        jsonResponse({ detail: "Sesión cerrada por inactividad", code: "session_idle" }, 418),
      );

      await expect(m.httpClient.get("/reactor-state")).rejects.toMatchObject({ status: 418 });

      expect(assign).toHaveBeenCalledOnce();
      expect(assign).toHaveBeenCalledWith(IDLE_LOGOUT);
      expect(received).toEqual([{ type: "closed" }]);
    });

    it("al cargar, un 418 session_idle de /auth/me hace el logout por inactividad", async () => {
      // P. ej. al volver a abrir el navegador: la cookie sigue, la sesion
      // vencio. Mostrar el login dejaria entrar sin contrasena (CAS sigue).
      const m = await load();
      const received = otherTabs();
      fetchMock.mockResolvedValueOnce(
        jsonResponse({ detail: "Sesión cerrada por inactividad", code: "session_idle" }, 418),
      );

      const state = await m.loadSession();

      expect(state.status).toBe("loading");
      expect(assign).toHaveBeenCalledWith(IDLE_LOGOUT);
      expect(received).toEqual([{ type: "closed" }]);
    });

    it("al cargar, un 418 session_required es que no hay sesion: se queda en el login", async () => {
      const m = await load();
      fetchMock.mockResolvedValueOnce(
        jsonResponse({ detail: "Sesión inexistente o vencida", code: "session_required" }, 418),
      );

      await expect(m.loadSession()).resolves.toMatchObject({ status: "anonymous", error: null });
      expect(assign).not.toHaveBeenCalled();
    });

    it("un vencimiento comun con la cuenta local ya cumplida es inactividad (vuelta de una suspension)", async () => {
      vi.useFakeTimers();
      const m = await load();
      m.watchSessionExpiry("authenticated");
      m.startSessionIdleTimer(5 * 60_000, 60_000, () => {});
      const client = m.createWsClient(WS_TOPICS.REACTOR_STATE, { onEvent: () => {} });
      client.connect();
      FakeWebSocket.last().serverOpen();

      // La PC durmio 10 minutos: el timer no corrio, y el session_idle se lo
      // llevo el vigilante del WebSocket. Lo que llega es un 1008 comun.
      vi.setSystemTime(Date.now() + 10 * 60_000);
      FakeWebSocket.last().serverClose(WS_CLOSE_CODES.POLICY_VIOLATION, "Sesión inexistente o vencida");

      expect(assign).toHaveBeenCalledOnce();
      expect(assign).toHaveBeenCalledWith(IDLE_LOGOUT);
    });

    it("un vencimiento comun antes de cumplirse la cuenta sigue siendo el comun", async () => {
      vi.useFakeTimers();
      const m = await load();
      m.watchSessionExpiry("authenticated");
      m.startSessionIdleTimer(5 * 60_000, 60_000, () => {});

      vi.advanceTimersByTime(2 * 60_000);
      // Logout en otra pestana o Single Logout.
      m.notifySessionExpired("expired");

      expect(assign).toHaveBeenCalledWith(
        "/login?error=session_expired&to=%2Fhistoricals%2FOP-1%3Fpage%3D2",
      );
    });

    it("un 418 session_required es el vencimiento comun", async () => {
      const m = await load();
      const received = otherTabs();
      m.watchSessionExpiry("authenticated");
      fetchMock.mockResolvedValue(
        jsonResponse({ detail: "Sesión inexistente o vencida", code: "session_required" }, 418),
      );

      await expect(m.httpClient.get("/reactor-state")).rejects.toMatchObject({ status: 418 });

      expect(assign).toHaveBeenCalledWith(
        "/login?error=session_expired&to=%2Fhistoricals%2FOP-1%3Fpage%3D2",
      );
      expect(received).toEqual([]);
    });

    it("un cierre 1008 session_idle hace el logout por inactividad", async () => {
      const m = await load();
      m.watchSessionExpiry("authenticated");
      const client = m.createWsClient(WS_TOPICS.REACTOR_STATE, { onEvent: () => {} });
      client.connect();
      FakeWebSocket.last().serverOpen();

      // Al volver de una suspension: el vigilante ya dio la sesion por inactiva.
      FakeWebSocket.last().serverClose(WS_CLOSE_CODES.POLICY_VIOLATION, "session_idle");

      expect(assign).toHaveBeenCalledOnce();
      expect(assign).toHaveBeenCalledWith(IDLE_LOGOUT);
    });

    it("el 1008 que llega durante el logout por inactividad no pisa la navegacion", async () => {
      const m = await load();
      m.watchSessionExpiry("authenticated");

      m.notifySessionExpired("idle");
      m.notifySessionExpired("idle");
      m.notifySessionExpired("expired");

      expect(assign).toHaveBeenCalledOnce();
      expect(assign).toHaveBeenCalledWith(IDLE_LOGOUT);
    });

    it("si otra pestana ya hizo el logout, va directo a /login?reason=idle", async () => {
      const m = await load();
      m.watchSessionExpiry("authenticated");

      m.notifySessionExpired("idle_elsewhere");

      expect(assign).toHaveBeenCalledOnce();
      expect(assign).toHaveBeenCalledWith("/login?reason=idle");
    });

    it("al cumplirse el tiempo, una pestana hace el logout y las demas van al login", async () => {
      vi.useFakeTimers();
      // Cada load() es otra pestana: modulos propios, canal propio.
      const first = await load();
      const second = await load();
      for (const tab of [first, second]) {
        tab.watchSessionExpiry("authenticated");
        tab.startSessionIdleTimer(5 * 60_000, 60_000, () => {});
      }

      vi.advanceTimersByTime(5 * 60_000);

      // Una navegacion por pestana. Sin orden: el canal falso entrega en el
      // momento, y la segunda navega antes de que la primera llegue a hacerlo.
      expect(assign).toHaveBeenCalledTimes(2);
      expect(assign.mock.calls).toEqual(
        expect.arrayContaining([[IDLE_LOGOUT], ["/login?reason=idle"]]),
      );
      // Sin actividad no hubo nada que avisar al servidor.
      expect(fetchMock).not.toHaveBeenCalled();
    });
  });

  it("loginPageUrl arma /login con la ruta a la que volver", async () => {
    const m = await load();

    expect(m.loginPageUrl({ pathname: "/realtime", search: "" })).toBe("/login?to=%2Frealtime");
    expect(m.loginPageUrl({ pathname: "/historicals/OP-1", search: "?page=2" })).toBe(
      "/login?to=%2Fhistoricals%2FOP-1%3Fpage%3D2",
    );
    expect(m.loginPageUrl({ pathname: "/realtime", search: "" }, "session_expired")).toBe(
      "/login?error=session_expired&to=%2Frealtime",
    );
  });

  it("sin sesion, el aviso no redirige: nunca hubo una sesion que se cerrara", async () => {
    const m = await load();
    expect(m.watchSessionExpiry("loading")).toBeUndefined();
    expect(m.watchSessionExpiry("anonymous")).toBeUndefined();

    m.notifySessionExpired();

    expect(assign).not.toHaveBeenCalled();
  });

  it("al dejar de tener sesion se deja de escuchar el aviso", async () => {
    const m = await load();
    const stop = m.watchSessionExpiry("authenticated");

    stop?.();
    m.notifySessionExpired();

    expect(assign).not.toHaveBeenCalled();
  });

  it("el 1008 que llega durante el logout no pisa la navegacion al backend", async () => {
    const m = await load();
    m.watchSessionExpiry("authenticated");

    m.logout();
    m.notifySessionExpired();

    expect(assign).toHaveBeenCalledOnce();
    expect(assign).toHaveBeenCalledWith("/api/v1/auth/logout");
  });

  it("una pagina restaurada del back-forward cache se recarga", async () => {
    const m = await load();

    m.reloadIfRestored({ persisted: false });
    expect(reload).not.toHaveBeenCalled();

    m.reloadIfRestored({ persisted: true });
    expect(reload).toHaveBeenCalledOnce();
  });
});
