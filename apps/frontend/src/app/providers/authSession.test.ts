// Logica de AuthProvider (authSession.ts). Se prueba sin montar el provider:
// el proyecto no tiene jsdom, y renderizar a HTML no ejecuta los efectos.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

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
  return { ...auth, ...session };
}

describe("authSession", () => {
  beforeEach(() => {
    fetchMock.mockReset();
    assign.mockReset();
    reload.mockReset();
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("window", {
      location: { pathname: "/historicals/OP-1", search: "?page=2", assign, reload },
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("me 200 -> authenticated, con el usuario en camelCase", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ id: "u-1", names: "Ana", last_names: null, full_name: "Ana" }),
    );
    const m = await load();

    const state = await m.loadSession();

    expect(state).toEqual({
      status: "authenticated",
      user: { id: "u-1", names: "Ana", lastNames: null, fullName: "Ana" },
      error: null,
    });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/auth/me");
  });

  it("me 418 -> anonymous, sin error y sin redirigir", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "Sesión inexistente o vencida" }, 418));
    const m = await load();

    const state = await m.loadSession();

    expect(state).toEqual({ status: "anonymous", user: null, error: null });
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

    m.logout();

    expect(assign).toHaveBeenCalledWith("/api/v1/auth/logout");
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
