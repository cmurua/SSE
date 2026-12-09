import { describe, expect, it } from "vitest";
import i18n from "@/i18n";
import { LANGUAGES } from "@/i18n/languages";
import type { ChartPoint } from "@/components/charts/types";
import {
  canScroll,
  dataSpan,
  DEFAULT_LIVE_WINDOW_MS,
  FOLLOW_LIVE,
  isFollowing,
  LIVE_WINDOWS_MS,
  liveWindowText,
  liveWindowUnit,
  scrollbarThumb,
  scrollKey,
  scrollTo,
  seriesUpTo,
  timeAtFraction,
  viewEnd,
  withWindow,
  type LiveView,
  type TimeSpan,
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

// --- Vista y barra (tarea 8.2) --------------------------------------------

const S = 1000;
const MIN = 60 * S;
/** 5 min guardados: de t = 0 a t = 300 s. */
const FULL: TimeSpan = { start: 0, end: 300 * S };
const paused = (endAt: number): LiveView => ({ follow: false, endAt });

/** Una muestra por segundo de `from` a `to` (segundos). */
function points(from: number, to: number): ChartPoint[] {
  const out: ChartPoint[] = [];
  for (let t = from; t <= to; t++) out.push({ t: t * S, v: t });
  return out;
}

describe("dataSpan (riel de la barra)", () => {
  it("va de la muestra mas vieja a la mas nueva de las series que se ven", () => {
    const series = { A: points(10, 300), B: points(5, 290), C: points(0, 400) };
    expect(dataSpan(series, ["A", "B"])).toEqual({ start: 5 * S, end: 300 * S });
  });

  it("sin muestras no hay riel", () => {
    expect(dataSpan({ A: [] }, ["A", "B"])).toBeNull();
    expect(dataSpan({}, [])).toBeNull();
  });
});

describe("canScroll / isFollowing", () => {
  it("se puede recorrer solo si hay mas guardado que la ventana", () => {
    expect(canScroll(FULL, 2 * MIN)).toBe(true);
    expect(canScroll(FULL, 5 * MIN)).toBe(false);
    // Los primeros segundos de la operacion.
    expect(canScroll({ start: 0, end: 20 * S }, 30 * S)).toBe(false);
    expect(canScroll(null, 10 * S)).toBe(false);
  });

  it("sin nada para recorrer la vista sigue el vivo aunque estuviera detenida", () => {
    expect(isFollowing(paused(100 * S), FULL, 2 * MIN)).toBe(false);
    expect(isFollowing(paused(100 * S), FULL, 5 * MIN)).toBe(true);
    expect(isFollowing(FOLLOW_LIVE, FULL, 2 * MIN)).toBe(true);
  });
});

describe("viewEnd (borde derecho del grafico)", () => {
  it("siguiendo el vivo, la ultima muestra", () => {
    expect(viewEnd(FOLLOW_LIVE, FULL, 2 * MIN)).toBe(300 * S);
  });

  it("detenida, el instante elegido: no se mueve con las muestras nuevas", () => {
    expect(viewEnd(paused(200 * S), FULL, 2 * MIN)).toBe(200 * S);
    expect(viewEnd(paused(200 * S), { start: 1 * S, end: 301 * S }, 2 * MIN)).toBe(200 * S);
  });

  it("si el buffer descarta muestras, la vista se corre lo justo para quedar dentro", () => {
    // Detenida en 130 s con 2 min: la ventana empieza en 10 s. Pasados 30 s
    // lo mas viejo es 30 s, asi que la vista pasa a terminar en 150 s.
    expect(viewEnd(paused(130 * S), { start: 30 * S, end: 330 * S }, 2 * MIN)).toBe(150 * S);
  });

  it("sin muestras no hay borde", () => {
    expect(viewEnd(FOLLOW_LIVE, null, 2 * MIN)).toBeNull();
  });
});

describe("scrollTo (mover la barra)", () => {
  it("hacia atras detiene la vista en ese instante", () => {
    expect(scrollTo(200 * S, FULL, 2 * MIN)).toEqual(paused(200 * S));
  });

  it("no pasa de lo mas viejo guardado", () => {
    expect(scrollTo(0, FULL, 2 * MIN)).toEqual(paused(120 * S));
  });

  it("llevarla al extremo derecho (o casi) vuelve a seguir el vivo", () => {
    expect(scrollTo(300 * S, FULL, 2 * MIN)).toEqual(FOLLOW_LIVE);
    expect(scrollTo(400 * S, FULL, 2 * MIN)).toEqual(FOLLOW_LIVE);
    expect(scrollTo(299.5 * S, FULL, 2 * MIN)).toEqual(FOLLOW_LIVE);
  });

  it("sin nada para recorrer, sigue el vivo", () => {
    expect(scrollTo(100 * S, FULL, 5 * MIN)).toEqual(FOLLOW_LIVE);
  });
});

describe("withWindow (cambiar la ventana)", () => {
  it("siguiendo el vivo, sigue", () => {
    expect(withWindow(FOLLOW_LIVE, FULL, 10 * S)).toEqual(FOLLOW_LIVE);
  });

  it("detenida, conserva el borde derecho", () => {
    expect(withWindow(paused(200 * S), FULL, 1 * MIN)).toEqual(paused(200 * S));
  });

  it("recortado a lo guardado si la ventana nueva no entra", () => {
    // Con 2 min, el borde no puede quedar antes de 120 s.
    expect(withWindow(paused(70 * S), FULL, 2 * MIN)).toEqual(paused(120 * S));
  });

  it("con 5 min no hay nada que recorrer: vuelve al vivo", () => {
    expect(withWindow(paused(200 * S), FULL, 5 * MIN)).toEqual(FOLLOW_LIVE);
  });
});

describe("scrollKey (teclado)", () => {
  const W = 1 * MIN;

  it("flechas: un decimo de la ventana", () => {
    expect(scrollKey("ArrowLeft", paused(200 * S), FULL, W)).toEqual(paused(194 * S));
    expect(scrollKey("ArrowDown", paused(200 * S), FULL, W)).toEqual(paused(194 * S));
    expect(scrollKey("ArrowRight", paused(200 * S), FULL, W)).toEqual(paused(206 * S));
    expect(scrollKey("ArrowUp", paused(200 * S), FULL, W)).toEqual(paused(206 * S));
  });

  it("desde el vivo, la flecha izquierda detiene la vista un paso atras", () => {
    expect(scrollKey("ArrowLeft", FOLLOW_LIVE, FULL, W)).toEqual(paused(294 * S));
  });

  it("Re Pag / Av Pag: una ventana entera", () => {
    expect(scrollKey("PageDown", paused(200 * S), FULL, W)).toEqual(paused(140 * S));
    expect(scrollKey("PageUp", paused(200 * S), FULL, W)).toEqual(paused(260 * S));
  });

  it("Inicio va a lo mas viejo y Fin vuelve al vivo", () => {
    expect(scrollKey("Home", FOLLOW_LIVE, FULL, W)).toEqual(paused(60 * S));
    expect(scrollKey("End", paused(200 * S), FULL, W)).toEqual(FOLLOW_LIVE);
  });

  it("otras teclas, o nada para recorrer: no hace nada", () => {
    expect(scrollKey("Enter", paused(200 * S), FULL, W)).toBeNull();
    expect(scrollKey("ArrowLeft", FOLLOW_LIVE, FULL, 5 * MIN)).toBeNull();
  });
});

describe("scrollbarThumb (manija)", () => {
  it("mide lo que la ventana ocupa de lo guardado y se ubica en su tramo", () => {
    // 1 min de 5: 20 % del riel. Terminando en 200 s, empieza en 140 s (46,7 %).
    const thumb = scrollbarThumb(FULL, 1 * MIN, 200 * S);
    expect(thumb.width).toBeCloseTo(20);
    expect(thumb.left).toBeCloseTo(46.667, 2);
  });

  it("siguiendo el vivo queda contra el extremo derecho", () => {
    const thumb = scrollbarThumb(FULL, 1 * MIN, 300 * S);
    expect(thumb.left + thumb.width).toBeCloseTo(100);
  });

  it("sin nada para recorrer ocupa todo el riel", () => {
    expect(scrollbarThumb(FULL, 5 * MIN, 300 * S)).toEqual({ left: 0, width: 100 });
    expect(scrollbarThumb(null, 10 * S, null)).toEqual({ left: 0, width: 100 });
  });
});

describe("timeAtFraction", () => {
  it("convierte una posicion del riel en un instante, sin salirse", () => {
    expect(timeAtFraction(FULL, 0.5)).toBe(150 * S);
    expect(timeAtFraction(FULL, -1)).toBe(0);
    expect(timeAtFraction(FULL, 2)).toBe(300 * S);
  });
});

describe("seriesUpTo (datos de la vista detenida)", () => {
  it("deja solo hasta el borde derecho, para que lo nuevo no se dibuje ni cambie la escala", () => {
    const series = { A: points(0, 300), B: points(0, 300) };
    const out = seriesUpTo(series, ["A", "B"], 200 * S);
    expect(out.A.at(-1)?.t).toBe(200 * S);
    expect(out.B).toHaveLength(201);
    // Lo anterior a la ventana queda: el grafico lo usa para entrar desde el borde.
    expect(out.A[0].t).toBe(0);
  });

  it("solo las series pedidas, y sin copiar las que ya terminan antes", () => {
    const series = { A: points(0, 100), B: points(0, 300) };
    const out = seriesUpTo(series, ["A"], 200 * S);
    expect(out.A).toBe(series.A);
    expect(out).not.toHaveProperty("B");
  });
});
