import { describe, expect, it } from "vitest";
import type { ChartPoint } from "@/components/charts/types";
import { markerScope, resolveMarker, snapMarker, type MarkerContext, type ScopedMarker } from "./chartMarker";

const T0 = Date.parse("2026-12-09T12:00:00Z");
const at = (second: number) => T0 + second * 1000;
const points = (seconds: number[]): ChartPoint[] => seconds.map((s) => ({ t: at(s), v: s }));

const TIME_SCOPE = markerScope("time", ["POTM4", "REACTM4"], "OP-1");
const saved = (marker: ScopedMarker["marker"], scope = TIME_SCOPE): ScopedMarker => ({ scope, marker });
const context = (overrides: Partial<MarkerContext> = {}): MarkerContext => ({
  scope: TIME_SCOPE,
  range: [at(0), at(60)],
  ...overrides,
});

describe("markerScope", () => {
  it("cambia con el modo, las variables (y su orden) y la operacion", () => {
    const base = markerScope("time", ["A", "B"], "OP-1");
    expect(markerScope("time", ["A", "B"], "OP-1")).toBe(base);
    expect(markerScope("xy", ["A", "B"], "OP-1")).not.toBe(base);
    expect(markerScope("time", ["A"], "OP-1")).not.toBe(base);
    expect(markerScope("time", ["B", "A"], "OP-1")).not.toBe(base);
    expect(markerScope("time", ["A", "B"], "OP-2")).not.toBe(base);
  });
});

describe("resolveMarker", () => {
  it("sin punto no hay nada que mostrar", () => {
    expect(resolveMarker(null, context())).toEqual({ stored: null, shown: null });
  });

  it("dentro del tramo se muestra tal cual, y lo guardado es el mismo objeto", () => {
    const marker = saved({ variableId: "POTM4", t: at(30) });
    const result = resolveMarker(marker, context());
    expect(result.stored).toBe(marker);
    expect(result.shown).toEqual({ variableId: "POTM4", t: at(30) });
  });

  it("con otro modo u otras variables se borra", () => {
    const marker = saved({ variableId: "POTM4", t: at(30) });
    expect(resolveMarker(marker, context({ scope: markerScope("xy", ["POTM4", "REACTM4"], "OP-1") }))).toEqual({
      stored: null,
      shown: null,
    });
    expect(resolveMarker(marker, context({ scope: markerScope("time", ["POTM4"], "OP-1") })).stored).toBeNull();
  });

  it("fuera del tramo, o sin nada a la vista, se borra", () => {
    const marker = saved({ variableId: "POTM4", t: at(30) });
    expect(resolveMarker(marker, context({ range: [at(31), at(90)] })).stored).toBeNull();
    expect(resolveMarker(marker, context({ range: null })).stored).toBeNull();
    // Los bordes cuentan como adentro.
    expect(resolveMarker(marker, context({ range: [at(30), at(90)] })).stored).toBe(marker);
  });

  it("con series para reubicarlo, pasa a la muestra mas cercana si su instante ya no esta", () => {
    const marker = saved({ variableId: "POTM4", t: at(31) });
    const result = resolveMarker(
      marker,
      context({ snapTo: { series: { POTM4: points([0, 20, 40, 60]) }, variableIds: ["POTM4"] } }),
    );
    expect(result.stored).toEqual({ scope: TIME_SCOPE, marker: { variableId: "POTM4", t: at(40) } });
    expect(result.shown).toEqual({ variableId: "POTM4", t: at(40) });
  });

  it("reubicado, si su instante sigue estando, no cambia", () => {
    const marker = saved({ variableId: "POTM4", t: at(20) });
    const result = resolveMarker(
      marker,
      context({ snapTo: { series: { POTM4: points([0, 20, 40]) }, variableIds: ["POTM4"] } }),
    );
    expect(result.stored).toBe(marker);
  });

  it("si no queda ninguna muestra para reubicarlo, se borra", () => {
    const marker = saved({ variableId: "POTM4", t: at(20) });
    const result = resolveMarker(marker, context({ snapTo: { series: {}, variableIds: ["POTM4"] } }));
    expect(result.stored).toBeNull();
  });

  it("adelante de lo dibujado se guarda pero no se muestra", () => {
    const marker = saved({ variableId: "POTM4", t: at(30) });
    const ahead = resolveMarker(marker, context({ shownUntil: at(10) }));
    expect(ahead).toEqual({ stored: marker, shown: null });
    const reached = resolveMarker(marker, context({ shownUntil: at(30) }));
    expect(reached.shown).toEqual(marker.marker);
  });
});

describe("snapMarker", () => {
  it("modo tiempo: la muestra de su variable mas cercana; a igual distancia, la anterior", () => {
    const series = { POTM4: points([0, 10, 20]), REACTM4: points([14]) };
    expect(snapMarker({ variableId: "POTM4", t: at(14) }, series, ["POTM4", "REACTM4"])).toEqual({
      variableId: "POTM4",
      t: at(10),
    });
    expect(snapMarker({ variableId: "POTM4", t: at(15) }, series, ["POTM4"])).toEqual({
      variableId: "POTM4",
      t: at(10),
    });
    expect(snapMarker({ variableId: "POTM4", t: at(99) }, series, ["POTM4"])).toEqual({
      variableId: "POTM4",
      t: at(20),
    });
    expect(snapMarker({ variableId: "OTRA", t: at(10) }, series, ["POTM4"])).toBeNull();
  });

  it("modo X·Y: el instante mas cercano en que las dos variables tienen valor", () => {
    // El instante 10 falta en REACTM4: no es un par.
    const series = { POTM4: points([0, 10, 20]), REACTM4: points([0, 20]) };
    expect(snapMarker({ t: at(11) }, series, ["POTM4", "REACTM4"])).toEqual({ t: at(20) });
    expect(snapMarker({ t: at(9) }, series, ["POTM4", "REACTM4"])).toEqual({ t: at(0) });
    expect(snapMarker({ t: at(9) }, series, ["POTM4"])).toBeNull();
  });
});
