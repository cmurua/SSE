import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// El estado vive en variables de modulo: cada test carga el modulo de cero.
async function load() {
  vi.resetModules();
  return await import("./session");
}

describe("session", () => {
  const assign = vi.fn();

  beforeEach(() => {
    assign.mockReset();
    vi.stubGlobal("window", { location: { assign } });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("sin handler, el aviso no hace nada", async () => {
    const session = await load();
    session.notifySessionExpired();

    // Y no queda marcado: el handler que se registre despues si se dispara.
    const handler = vi.fn();
    session.setOnSessionExpired(handler);
    session.notifySessionExpired();
    expect(handler).toHaveBeenCalledOnce();
  });

  it("dispara el handler una sola vez aunque lleguen varios avisos", async () => {
    const session = await load();
    const handler = vi.fn();
    session.setOnSessionExpired(handler);

    session.notifySessionExpired();
    session.notifySessionExpired();

    expect(handler).toHaveBeenCalledOnce();
    expect(handler).toHaveBeenCalledWith("expired");
  });

  it("le pasa al handler como termino la sesion; gana el primer aviso", async () => {
    const session = await load();
    const handler = vi.fn();
    session.setOnSessionExpired(handler);

    // Un 1008 session_idle y, casi a la vez, el aviso de otra pestana.
    session.notifySessionExpired("idle");
    session.notifySessionExpired("idle_elsewhere");

    expect(handler.mock.calls).toEqual([["idle"]]);
  });

  it.each([
    ["session_idle", "idle"],
    ["session_required", "expired"],
    ["Sesión inexistente o vencida", "expired"],
    ["", "expired"],
    [undefined, "expired"],
  ])("el code o motivo %j es %s", async (code, end) => {
    const session = await load();

    expect(session.sessionEndFromCode(code)).toBe(end);
  });

  it("despues de salir de la pagina ignora los avisos (p. ej. el 1008 del logout)", async () => {
    const session = await load();
    const handler = vi.fn();
    session.setOnSessionExpired(handler);

    session.leavePage("/api/v1/auth/logout");
    session.notifySessionExpired();

    expect(assign).toHaveBeenCalledWith("/api/v1/auth/logout");
    expect(handler).not.toHaveBeenCalled();
  });
});
