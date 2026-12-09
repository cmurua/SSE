import { describe, expect, it } from "vitest";
import i18n from "@/i18n";
import { LANGUAGES } from "@/i18n/languages";
import type { DataFreshness } from "../services/dataFreshness";
import { liveWindowText } from "../services/liveViewport";
import { formatTime } from "@/features/operation-viewer/services/instantValues";
import { resolveMarker, type ScopedMarker } from "@/features/operation-viewer/services/chartMarker";
import {
  countsAsLiveViewing,
  liveChartTitle,
  liveExportWindow,
  liveMarkerContext,
  operationStartedAt,
  realtimeScreen,
  streamOperationId,
  type RealtimeScreen,
} from "../services/realtimePage";

describe("realtimeScreen", () => {
  it("habilita el modulo solo con el reactor operando (RF04)", () => {
    expect(realtimeScreen("operating")).toBe("available");
    expect(realtimeScreen("stopped")).toBe("unavailable");
  });

  it("sin conexion no habilita el modulo ni lo muestra como reactor detenido", () => {
    expect(realtimeScreen("disconnected")).toBe("unknown");
  });

  it("mientras llega el primer estado no decide nada", () => {
    expect(realtimeScreen("loading")).toBe("loading");
  });

  it("conecta el stream solo con el reactor operando, y no lo corta por un corte de reactor.state", () => {
    expect(streamOperationId(null)).toBeNull();
    expect(streamOperationId({ sermo: false, operation_id: null })).toBeNull();
    // `state` es el ultimo valor recibido: sigue ahi aunque la conexion de
    // reactor.state se haya cortado, asi que el stream no se cierra.
    expect(streamOperationId({ sermo: true, operation_id: "OP-1" })).toBe("OP-1");
  });

  it("la hora de inicio es updated_at solo con el reactor operando", () => {
    expect(operationStartedAt(null)).toBeNull();
    expect(operationStartedAt({ sermo: false, updated_at: "2026-11-18T14:00:00Z" })).toBeNull();
    expect(operationStartedAt({ sermo: true, updated_at: "2026-11-18T14:00:00Z" })).toBe(
      "2026-11-18T14:00:00Z",
    );
  });

  // Claves que usa la pagina, con su namespace. Si se agrega una, sumarla
  // aca. Las de los componentes compartidos (viewer.*) se prueban en
  // operation-viewer.
  const KEYS = [
    "realtime:title",
    "realtime:unavailable.title",
    "realtime:unavailable.goHistoricals",
    "realtime:unknown.title",
    "realtime:unknown.serverLost",
    "realtime:unknown.signalLost",
    "realtime:loading",
    "realtime:subscribeErrors.invalid_message",
    "realtime:subscribeErrors.unknown_variable",
    "realtime:subscribeErrors.too_many_variables",
    "realtime:subscribeErrors.generic",
    "realtime:operation.data",
    "realtime:operation.id",
    "realtime:operation.start",
    "realtime:operation.duration",
    "realtime:operation.lastUpdate",
    "realtime:operation.freshness.live",
    "realtime:operation.freshness.stale",
    "realtime:operation.freshness.staleFor",
    "realtime:operation.freshness.connecting",
    "realtime:operation.freshness.waiting",
    "realtime:operation.freshness.idle",
    "realtime:statsWindow",
    "realtime:window.label",
    "realtime:window.aria",
    "realtime:window.seconds",
    "realtime:window.minutes",
    "realtime:scroll.label",
    "realtime:scroll.valueText",
    "realtime:scroll.nothingMore",
    "realtime:scroll.backToLive",
    "realtime:scroll.viewingUntil",
    "realtime:scroll.live",
    "realtime:scroll.pausedHint",
    "common:viewer.export.image.liveWindow",
    "common:chart.empty.title",
    "common:chart.empty.lead",
    "common:chart.waiting",
    "common:chart.xyNeedsTwo",
    "common:chart.axisX",
    "common:chart.axisY",
    "common:chart.ariaXY",
    "common:chart.timeAxis",
    "common:chart.axisLeft",
    "common:chart.axisRight",
    "common:chart.ariaTime",
    "common:sermo.reactor",
    "common:sermo.status.stopped",
    "common:sermo.status.disconnected",
  ];

  it.each(LANGUAGES)("todas las claves tienen traduccion en %s", (lng) => {
    for (const key of KEYS) {
      expect(i18n.exists(key, { lng, fallbackLng: false }), key).toBe(true);
    }
  });
});

describe("liveExportWindow (nombre del PNG en vivo)", () => {
  const STARTED = "2026-11-27T12:00:00.000Z";
  const at = (seconds: number) => Date.parse(STARTED) + seconds * 1000;

  it("los ultimos 5 min hasta la ultima muestra, desde el inicio de la operacion", () => {
    expect(liveExportWindow(STARTED, at(3600), 300_000)).toEqual({ start: 3300, end: 3600 });
  });

  it("con una ventana corta, solo ese tramo (tarea 8.1)", () => {
    expect(liveExportWindow(STARTED, at(3600), 10_000)).toEqual({ start: 3590, end: 3600 });
    expect(liveExportWindow(STARTED, at(3600), 120_000)).toEqual({ start: 3480, end: 3600 });
  });

  it("no empieza antes de la operacion", () => {
    expect(liveExportWindow(STARTED, at(120), 300_000)).toEqual({ start: 0, end: 120 });
  });

  it("acepta los timestamps del backend con microsegundos", () => {
    expect(liveExportWindow("2026-11-27T12:00:00.123456+00:00", at(60), 300_000)?.end).toBeCloseTo(
      59.877,
    );
  });

  it("sin inicio o sin muestras no hay ventana", () => {
    expect(liveExportWindow(null, at(60), 300_000)).toBeNull();
    expect(liveExportWindow(STARTED, null, 300_000)).toBeNull();
    expect(liveExportWindow("no es una fecha", at(60), 300_000)).toBeNull();
  });
});

describe("countsAsLiveViewing (actividad por visualizacion en vivo, D1)", () => {
  it("cuenta con la pestana visible, la operacion en curso y muestras llegando", () => {
    expect(countsAsLiveViewing({ visibility: "visible", screen: "available", freshness: "live" })).toBe(
      true,
    );
  });

  it("con la pestana oculta no cuenta: nadie la esta mirando", () => {
    expect(countsAsLiveViewing({ visibility: "hidden", screen: "available", freshness: "live" })).toBe(
      false,
    );
  });

  it.each<RealtimeScreen>(["unavailable", "unknown", "loading"])(
    "sin operacion en curso (pantalla %s) no cuenta",
    (screen) => {
      expect(countsAsLiveViewing({ visibility: "visible", screen, freshness: "live" })).toBe(false);
    },
  );

  it.each<DataFreshness>(["connecting", "idle", "waiting", "stale"])(
    "sin muestras llegando (%s) no cuenta",
    (freshness) => {
      expect(countsAsLiveViewing({ visibility: "visible", screen: "available", freshness })).toBe(
        false,
      );
    },
  );
});

describe("subtitulo del PNG en vivo (tarea 8.1)", () => {
  it("dice la ventana elegida, en segundos o en minutos", () => {
    const t = i18n.getFixedT("es");
    const subtitle = (ms: number) =>
      t("common:viewer.export.image.liveWindow", {
        variables: "POT, TEMP",
        window: liveWindowText(t, ms),
        until: "14:32:10",
      });
    expect(subtitle(10_000)).toBe("POT, TEMP · últimos 10 s, hasta las 14:32:10");
    expect(subtitle(120_000)).toBe("POT, TEMP · últimos 2 min, hasta las 14:32:10");
  });

  it.each(LANGUAGES)("en %s no queda ninguna variable sin reemplazar", (lng) => {
    const t = i18n.getFixedT(lng);
    const text = t("common:viewer.export.image.liveWindow", {
      variables: "POT",
      window: liveWindowText(t, 30_000),
      until: "14:32:10",
    });
    expect(text).toContain("30 s");
    expect(text).not.toContain("{{");
  });
});

describe("liveChartTitle (tarea 8.3)", () => {
  const t = i18n.getFixedT("es");
  const AT = Date.UTC(2026, 11, 8, 17, 32, 10);

  it("siguiendo el vivo, solo el modo", () => {
    expect(liveChartTitle(t, "time", null)).toBe("Variable vs. tiempo");
    expect(liveChartTitle(t, "xy", null)).toBe("Variable vs. variable");
  });

  it("con la vista detenida, hasta que hora se ve", () => {
    expect(liveChartTitle(t, "time", AT)).toBe(`Variable vs. tiempo · Viendo hasta ${formatTime(AT)}`);
  });

  it.each(LANGUAGES)("en %s no queda ninguna variable sin reemplazar", (lng) => {
    const title = liveChartTitle(i18n.getFixedT(lng), "xy", AT);
    expect(title).toContain(formatTime(AT));
    expect(title).not.toContain("{{");
  });
});

describe("punto marcado en vivo (tarea 8.4)", () => {
  const T0 = Date.parse("2026-12-09T12:00:00Z");
  const at = (second: number) => T0 + second * 1000;
  const live = {
    operationId: "OP-1",
    mode: "time" as const,
    variableIds: ["POTM4", "REACTM4"],
    windowMs: 10_000,
  };
  /** El punto marcado en la muestra del segundo 5, con el grafico de `live`. */
  const marked = (): ScopedMarker => ({
    scope: liveMarkerContext({ ...live, end: at(10) }).scope,
    marker: { variableId: "POTM4", t: at(5) },
  });

  it("marcarlo no detiene el grafico: sigue a la vista mientras llegan muestras", () => {
    const saved = marked();
    for (const end of [at(10), at(12), at(15)]) {
      const { stored, shown } = resolveMarker(saved, liveMarkerContext({ ...live, end }));
      expect(stored).toBe(saved);
      expect(shown).toEqual(saved.marker);
    }
  });

  it("cuando su muestra sale de la ventana visible se borra", () => {
    expect(resolveMarker(marked(), liveMarkerContext({ ...live, end: at(16) })).stored).toBeNull();
  });

  it("con una ventana mas corta, sale antes", () => {
    const shorter = liveMarkerContext({ ...live, windowMs: 3_000, end: at(10) });
    // La ventana es parte del tramo, no del grafico: el punto vale si cae.
    expect(resolveMarker(marked(), shorter).stored).toBeNull();
  });

  it("con la vista detenida vale la ventana de la vista, no la del vivo", () => {
    // Detenida en el segundo 8 aunque el vivo vaya por el 30.
    const stopped = liveMarkerContext({ ...live, end: at(8) });
    expect(resolveMarker(marked(), stopped).shown).toEqual(marked().marker);
  });

  it("cambiar de variables, de modo o de operacion lo borra", () => {
    const end = at(10);
    expect(resolveMarker(marked(), liveMarkerContext({ ...live, end, variableIds: ["POTM4"] })).stored).toBeNull();
    expect(resolveMarker(marked(), liveMarkerContext({ ...live, end, mode: "xy" })).stored).toBeNull();
    expect(resolveMarker(marked(), liveMarkerContext({ ...live, end, operationId: "OP-2" })).stored).toBeNull();
  });

  it("sin muestras no hay punto", () => {
    expect(resolveMarker(marked(), liveMarkerContext({ ...live, end: null })).stored).toBeNull();
  });
});
