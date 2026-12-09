// @vitest-environment happy-dom
//
// El hook guarda lo que deciden las reglas de services/chartMarker.ts. Lo que
// se prueba aca es que un punto que las reglas borran queda borrado: si no,
// volver atras (la vista detenida en vivo, o la manija de la ventana)
// lo haria reaparecer.
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { markerScope, type MarkerContext } from "../services/chartMarker";
import { useChartMarker } from "./useChartMarker";

const T0 = Date.parse("2026-12-09T12:00:00Z");
const at = (second: number) => T0 + second * 1000;
const scope = markerScope("time", ["POTM4"], "OP-1");
const context = (from: number, to: number): MarkerContext => ({ scope, range: [at(from), at(to)] });

afterEach(cleanup);

describe("useChartMarker", () => {
  it("guarda el punto marcado y lo borra a pedido", () => {
    const { result } = renderHook(() => useChartMarker(context(0, 10)));
    expect(result.current.marker).toBeNull();
    act(() => result.current.onMarkerChange({ variableId: "POTM4", t: at(5) }));
    expect(result.current.marker).toEqual({ variableId: "POTM4", t: at(5) });
    act(() => result.current.onMarkerChange(null));
    expect(result.current.marker).toBeNull();
  });

  it("un punto que salio del tramo no vuelve al volver atras", () => {
    const { result, rerender } = renderHook(({ ctx }) => useChartMarker(ctx), {
      initialProps: { ctx: context(0, 10) },
    });
    act(() => result.current.onMarkerChange({ variableId: "POTM4", t: at(5) }));
    rerender({ ctx: context(6, 16) });
    expect(result.current.marker).toBeNull();
    rerender({ ctx: context(0, 10) });
    expect(result.current.marker).toBeNull();
  });

  it("un punto oculto (adelante del cursor) se conserva", () => {
    const { result, rerender } = renderHook(({ ctx }) => useChartMarker(ctx), {
      initialProps: { ctx: context(0, 10) },
    });
    act(() => result.current.onMarkerChange({ variableId: "POTM4", t: at(5) }));
    rerender({ ctx: { ...context(0, 10), shownUntil: at(1) } });
    expect(result.current.marker).toBeNull();
    rerender({ ctx: { ...context(0, 10), shownUntil: at(8) } });
    expect(result.current.marker).toEqual({ variableId: "POTM4", t: at(5) });
  });
});
