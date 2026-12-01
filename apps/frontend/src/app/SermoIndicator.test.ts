import { describe, expect, it } from "vitest";
import i18n from "@/i18n";
import { LANGUAGES } from "@/i18n/languages";
import type { ReactorView } from "@/store/reactorStateStore";
import { describeSermo } from "./sermoIndicatorModel";

const VIEWS: ReactorView[] = ["operating", "stopped", "disconnected", "loading"];

describe("describeSermo", () => {
  it("operando: EN OPERACION, verde y pulsando", () => {
    expect(describeSermo({ view: "operating", connection: "open" })).toMatchObject({
      tone: "on",
      statusKey: "sermo.status.operating",
      pulse: true,
    });
  });

  it("detenido: DETENIDO, gris", () => {
    expect(describeSermo({ view: "stopped", connection: "open" })).toMatchObject({
      tone: "off",
      statusKey: "sermo.status.stopped",
    });
  });

  it("sin conexion no se muestra como detenido: ni OFF ni DETENIDO, y sin pulso", () => {
    const model = describeSermo({ view: "disconnected", connection: "reconnecting" });
    expect(model).toMatchObject({
      tone: "lost",
      statusKey: "sermo.status.disconnected",
      pulse: false,
    });
  });

  it("los cuatro estados se distinguen por color y por texto", () => {
    const models = VIEWS.map((view) => describeSermo({ view, connection: "open" }));
    expect(new Set(models.map((m) => m.tone)).size).toBe(VIEWS.length);
    expect(new Set(models.map((m) => m.statusKey)).size).toBe(VIEWS.length);
  });

  it.each(LANGUAGES)("en %s ningun texto nombra la senal SERMO", (lng) => {
    for (const view of VIEWS) {
      const model = describeSermo({ view, connection: "open" });
      for (const key of [model.statusKey, model.hintKey]) {
        expect(i18n.t(key, { lng, ns: "common" })).not.toMatch(/SERMO/i);
      }
    }
  });

  it("explica la causa de la desconexion en el tooltip", () => {
    expect(describeSermo({ view: "disconnected", connection: "reconnecting" }).hintKey).toBe(
      "sermo.hint.serverLost",
    );
    expect(describeSermo({ view: "disconnected", connection: "closed" }).hintKey).toBe(
      "sermo.hint.serverLost",
    );
    // WebSocket abierto pero sin senal MQTT (source_connected: false).
    expect(describeSermo({ view: "disconnected", connection: "open" }).hintKey).toBe(
      "sermo.hint.signalLost",
    );
  });

  it.each(LANGUAGES)("todas las claves tienen traduccion en %s", (lng) => {
    const connections = ["open", "reconnecting"] as const;
    const keys = new Set(["sermo.reactor"]);
    for (const view of VIEWS) {
      for (const connection of connections) {
        const model = describeSermo({ view, connection });
        keys.add(model.statusKey).add(model.hintKey);
      }
    }
    for (const key of keys) {
      expect(i18n.exists(key, { lng, ns: "common", fallbackLng: false }), key).toBe(true);
    }
  });
});
