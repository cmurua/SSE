import { describe, expect, it } from "vitest";
import i18n from "@/i18n";
import { LANGUAGES } from "@/i18n/languages";
import {
  DEFAULT_LIVE_WINDOW_MS,
  LIVE_WINDOWS_MS,
  liveWindowText,
  liveWindowUnit,
} from "./liveViewport";
import { REALTIME_WINDOW_MS } from "./realtimeBuffer";

describe("ventanas del grafico en vivo", () => {
  it("ofrece 10 s, 30 s, 1 min, 2 min y 5 min, en ese orden", () => {
    expect(LIVE_WINDOWS_MS).toEqual([10_000, 30_000, 60_000, 120_000, 300_000]);
  });

  it("la mas larga es lo que guarda el buffer, y es la de por defecto", () => {
    // Si el buffer se achica, una opcion mostraria menos de lo que dice.
    expect(Math.max(...LIVE_WINDOWS_MS)).toBe(REALTIME_WINDOW_MS);
    expect(DEFAULT_LIVE_WINDOW_MS).toBe(REALTIME_WINDOW_MS);
  });

  it("menos de un minuto se nombra en segundos, el resto en minutos", () => {
    expect(liveWindowUnit(10_000)).toEqual({ unit: "seconds", value: 10 });
    expect(liveWindowUnit(30_000)).toEqual({ unit: "seconds", value: 30 });
    expect(liveWindowUnit(60_000)).toEqual({ unit: "minutes", value: 1 });
    expect(liveWindowUnit(300_000)).toEqual({ unit: "minutes", value: 5 });
  });

  it("el texto de cada opcion", () => {
    const t = i18n.getFixedT("es");
    expect(LIVE_WINDOWS_MS.map((ms) => liveWindowText(t, ms))).toEqual([
      "10 s",
      "30 s",
      "1 min",
      "2 min",
      "5 min",
    ]);
  });

  it.each(LANGUAGES)("en %s el texto lleva el numero y no queda ninguna variable sin reemplazar", (lng) => {
    const t = i18n.getFixedT(lng);
    for (const ms of LIVE_WINDOWS_MS) {
      const text = liveWindowText(t, ms);
      expect(text).toContain(String(liveWindowUnit(ms).value));
      expect(text).not.toContain("{{");
    }
  });
});
