// @vitest-environment happy-dom
//
// El aviso previo al cierre por inactividad (ADR 0007, tarea 4.4), montado
// con la cuenta real (useIdleTimer) y timers simulados. Es el unico archivo
// con DOM (happy-dom): hace falta para los clics, el foco y los eventos de
// la pagina. La cuenta en si se prueba en hooks/useIdleTimer.test.ts.
//
// Cada <Tab> es una pestana: sessionChannel() devuelve un canal nuevo en
// cada llamada (en el navegador es uno por pestana), sobre
// FakeBroadcastChannel. POST /auth/activity y el aviso de que se cumplio el
// tiempo (notifySessionExpired, que en la app hace el logout) son espias.
import { act, cleanup, fireEvent, render, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "@/i18n";
import { AuthContext, type AuthContextValue } from "@/app/providers/authContext";
import { notifySessionExpired } from "@/services/api/session";
import { FakeBroadcastChannel } from "@/test/FakeBroadcastChannel";
import { useIdleTimer } from "../hooks/useIdleTimer";
import { authApi } from "../services/authApi";
import { IdleWarningDialog } from "./IdleWarningDialog";

vi.mock("../services/activity", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../services/activity")>();
  return { ...actual, sessionChannel: () => actual.openSessionChannel() };
});

vi.mock("@/services/api/session", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/session")>()),
  notifySessionExpired: vi.fn(),
}));

const SECOND = 1_000;
const MINUTE = 60 * SECOND;
const TIMEOUT = 5 * MINUTE;
const T0 = new Date("2026-12-04T10:00:00Z").getTime();

const STAY = "Seguir conectado";
const LOGOUT_NOW = "Cerrar sesión ahora";

let activity: ReturnType<typeof vi.spyOn>;

beforeEach(async () => {
  vi.useFakeTimers();
  vi.setSystemTime(T0);
  FakeBroadcastChannel.reset();
  vi.stubGlobal("BroadcastChannel", FakeBroadcastChannel);
  activity = vi.spyOn(authApi, "activity").mockResolvedValue(undefined);
  vi.mocked(notifySessionExpired).mockClear();
  await i18n.changeLanguage("es");
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

/** Una pestana con sesion: la cuenta real y el dialogo. */
function Tab({ logout }: { logout: AuthContextValue["logout"] }) {
  const idle = useIdleTimer(TIMEOUT);
  const value: AuthContextValue = {
    status: "authenticated",
    user: { id: "u1", names: "Ada", lastNames: "Lovelace", fullName: "Ada Lovelace" },
    error: null,
    login: vi.fn(),
    logout,
    idle,
  };
  return (
    <AuthContext.Provider value={value}>
      <IdleWarningDialog />
    </AuthContext.Provider>
  );
}

function openTab(logout: AuthContextValue["logout"] = vi.fn()) {
  const { container } = render(<Tab logout={logout} />);
  return {
    logout,
    dialog: () => within(container).queryByRole("alertdialog"),
    stay: () => within(container).getByRole("button", { name: STAY }),
    logoutNow: () => within(container).getByRole("button", { name: LOGOUT_NOW }),
  };
}

/** Avanza el reloj hasta `ms` desde el inicio del test. */
function advanceTo(ms: number) {
  act(() => {
    vi.advanceTimersByTime(T0 + ms - Date.now());
  });
}

describe("IdleWarningDialog", () => {
  it("aparece 60 s antes del cierre, con la cuenta regresiva", () => {
    const tab = openTab();

    advanceTo(4 * MINUTE - 1);
    expect(tab.dialog()).toBeNull();

    advanceTo(4 * MINUTE);
    const dialog = tab.dialog();
    expect(dialog).not.toBeNull();
    expect(dialog).toHaveProperty("textContent", expect.stringContaining("1:00"));

    advanceTo(4 * MINUTE + SECOND);
    expect(tab.dialog()?.textContent).toContain("0:59");

    advanceTo(4 * MINUTE + 50 * SECOND);
    expect(tab.dialog()?.textContent).toContain("0:10");
  });

  it("es accesible: alertdialog modal, con titulo, mensaje y el foco en Seguir conectado", () => {
    const tab = openTab();
    advanceTo(4 * MINUTE);

    const dialog = tab.dialog()!;
    expect(dialog.getAttribute("aria-modal")).toBe("true");
    const title = document.getElementById(dialog.getAttribute("aria-labelledby")!);
    const message = document.getElementById(dialog.getAttribute("aria-describedby")!);
    expect(title?.textContent).toBe("La sesión está por cerrarse");
    expect(message?.textContent).toBe("Por inactividad, la sesión se va a cerrar en 1:00.");
    expect(document.activeElement).toBe(tab.stay());
  });

  it("Tab y Shift+Tab no salen del dialogo", () => {
    const tab = openTab();
    advanceTo(4 * MINUTE);

    tab.logoutNow().focus();
    fireEvent.keyDown(tab.logoutNow(), { key: "Tab" });
    expect(document.activeElement).toBe(tab.stay());

    fireEvent.keyDown(tab.stay(), { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(tab.logoutNow());
  });

  it("Seguir conectado lo cierra, avisa al servidor en el momento y reinicia la cuenta", () => {
    const tab = openTab();
    advanceTo(4 * MINUTE + 50 * SECOND);
    const sentBefore = activity.mock.calls.length;

    fireEvent.click(tab.stay());

    expect(tab.dialog()).toBeNull();
    expect(activity).toHaveBeenCalledTimes(sentBefore + 1);

    // La cuenta corre desde el clic: el aviso vuelve 4 minutos despues.
    advanceTo(8 * MINUTE + 50 * SECOND - 1);
    expect(tab.dialog()).toBeNull();
    advanceTo(8 * MINUTE + 50 * SECOND);
    expect(tab.dialog()?.textContent).toContain("1:00");
  });

  it("un pointermove con el dialogo abierto no lo cierra (ni scroll, wheel o una tecla)", () => {
    const tab = openTab();

    // Sin el aviso, el movimiento si cuenta: la pagina esta conectada.
    advanceTo(MINUTE);
    fireEvent.pointerMove(document.body);
    advanceTo(4 * MINUTE);
    expect(tab.dialog()).toBeNull();

    advanceTo(5 * MINUTE);
    expect(tab.dialog()).not.toBeNull();

    fireEvent.pointerMove(tab.dialog()!);
    fireEvent.pointerMove(document.body);
    fireEvent.scroll(window);
    fireEvent.wheel(document.body);
    fireEvent.keyDown(document.body, { key: "a" });

    // Sigue abierto y la sesion se cierra a la hora de siempre: esos eventos
    // no reiniciaron la cuenta.
    advanceTo(6 * MINUTE - SECOND);
    expect(tab.dialog()?.textContent).toContain("0:01");
    expect(notifySessionExpired).not.toHaveBeenCalled();
    advanceTo(6 * MINUTE);
    expect(notifySessionExpired).toHaveBeenCalledWith("idle");
  });

  it("Cerrar sesión ahora hace el logout manual", () => {
    const tab = openTab();
    advanceTo(4 * MINUTE);

    fireEvent.click(tab.logoutNow());

    expect(tab.logout).toHaveBeenCalledTimes(1);
    // Sin motivo: no es el cierre por inactividad.
    expect(tab.logout).toHaveBeenCalledWith();
  });

  it("aparece en todas las pestanas y Seguir conectado en una lo cierra en todas", () => {
    const a = openTab();
    // La otra pestana se abrio medio segundo despues: por su cuenta, el
    // aviso le apareceria a las 4:00.5. Aparece a la vez por el mensaje
    // `warning` de la primera.
    advanceTo(SECOND / 2);
    const b = openTab();

    advanceTo(4 * MINUTE);
    expect(a.dialog()).not.toBeNull();
    expect(b.dialog()).not.toBeNull();
    expect(b.dialog()?.textContent).toContain("1:00");

    advanceTo(4 * MINUTE + 50 * SECOND);
    fireEvent.click(a.stay());

    expect(a.dialog()).toBeNull();
    expect(b.dialog()).toBeNull();
  });
});
