// Geometria del grafico, en sus dos modos (variable vs. tiempo y variable
// vs. variable): escalas, marcas de los ejes, trazados y que eje usa cada
// variable. Funciones puras, sin React ni DOM, para probarlas sin renderizar.
// PlaceholderChartAdapter solo dibuja lo que devuelven computeTimeChart y
// computeXYChart.
import type { ChartPoint, ChartVariable, TimeChartMarker, XYChartMarker } from "../../types";

export const PADDING = { top: 16, bottom: 42, left: 64, right: 24, rightDual: 64 };

/** Cuantas marcas pedir en el eje Y. El resultado puede tener una o dos mas o
 *  menos: se priorizan los valores redondos. */
const Y_TICK_TARGET = 5;
/** Ancho minimo en px por marca del eje X, para que las horas no se pisen. */
const X_TICK_MIN_PX = 90;
/** Margen del eje Y respecto de los datos, como fraccion del rango. */
const Y_PADDING = 0.05;
/** Un hueco entre muestras de mas de GAP_FACTOR veces el intervalo tipico
 *  corta la linea: unir los extremos esconderia un corte de datos. */
const GAP_FACTOR = 3;

export type Scale = (value: number) => number;

export function linearScale(d0: number, d1: number, r0: number, r1: number): Scale {
  const span = d1 - d0 || 1;
  return (value) => r0 + ((value - d0) / span) * (r1 - r0);
}

// --- Eje Y ---------------------------------------------------------------

export interface NiceScale {
  min: number;
  max: number;
  step: number;
  ticks: number[];
}

/** Decimales que hacen falta para mostrar multiplos de `step` sin ruido de
 *  coma flotante (0.1 + 0.2). */
function stepDecimals(step: number): number {
  return Math.max(0, -Math.floor(Math.log10(step)));
}

function niceStep(rough: number): number {
  const magnitude = 10 ** Math.floor(Math.log10(rough));
  const normalized = rough / magnitude;
  const factor = normalized < 1.5 ? 1 : normalized < 3 ? 2 : normalized < 7 ? 5 : 10;
  return factor * magnitude;
}

/**
 * Escala con marcas redondas (1, 2 o 5 x 10^n) que cubre [lo, hi]. Los
 * extremos del eje caen en una marca. Un rango nulo (una senal constante) se
 * abre alrededor del valor para que la linea quede en el medio.
 */
export function niceScale(lo: number, hi: number, count = Y_TICK_TARGET): NiceScale {
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) [lo, hi] = [0, 1];
  if (lo > hi) [lo, hi] = [hi, lo];
  if (lo === hi) {
    const pad = Math.abs(lo) * 0.1 || 1;
    [lo, hi] = [lo - pad, hi + pad];
  }

  const step = niceStep((hi - lo) / count);
  const decimals = stepDecimals(step);
  const first = Math.floor(lo / step);
  const last = Math.ceil(hi / step);
  const ticks: number[] = [];
  for (let i = first; i <= last; i++) ticks.push(Number((i * step).toFixed(decimals)) || 0);
  return { min: ticks[0], max: ticks[ticks.length - 1], step, ticks };
}

/** Etiqueta de una marca del eje Y. Notacion cientifica para magnitudes muy
 *  grandes o muy chicas; si no, los decimales que pide el paso. */
export function formatTick(value: number, step: number): string {
  const magnitude = Math.abs(value);
  if (magnitude !== 0 && (magnitude >= 1e5 || magnitude < 1e-3)) {
    const [mantissa, exponent] = value.toExponential().split("e");
    return `${Number(Number(mantissa).toPrecision(3))}e${Number(exponent)}`;
  }
  return value.toFixed(stepDecimals(step));
}

// --- Eje X (tiempo) -------------------------------------------------------

const SECOND = 1000;
const MINUTE = 60 * SECOND;
const HOUR = 60 * MINUTE;
const TIME_STEPS = [
  1, 2, 5, 10, 15, 30,
].map((s) => s * SECOND)
  .concat([1, 2, 5, 10, 15, 30].map((m) => m * MINUTE))
  .concat([1, 2, 3, 6, 12, 24].map((h) => h * HOUR));

/** Marcas del eje de tiempo en horas redondas del reloj (14:03:00,
 *  14:03:30...), no en posiciones fijas: asi no cambian de etiqueta en cada
 *  muestra mientras la ventana avanza. */
export function timeTicks(t0: number, t1: number, maxTicks: number) {
  const span = t1 - t0;
  const step = TIME_STEPS.find((s) => span / s <= maxTicks) ?? TIME_STEPS[TIME_STEPS.length - 1];
  const ticks: number[] = [];
  for (let t = Math.ceil(t0 / step) * step; t <= t1; t += step) ticks.push(t);
  return { step, ticks };
}

/** Hora local del navegador: "14:03:27", o "14:03" si no hacen falta los
 *  segundos. */
export function formatClock(t: number, withSeconds: boolean): string {
  const date = new Date(t);
  const parts = [date.getHours(), date.getMinutes()];
  if (withSeconds) parts.push(date.getSeconds());
  return parts.map((n) => String(n).padStart(2, "0")).join(":");
}

// --- Trazados -------------------------------------------------------------

/** Hueco a partir del cual se corta la linea: GAP_FACTOR veces la mediana
 *  del intervalo entre muestras. Se deduce de los datos para que sirva igual
 *  a 1 Hz en vivo que con otra cadencia en los historicos. */
export function gapThreshold(points: readonly { t: number }[]): number {
  if (points.length < 2) return Infinity;
  const deltas: number[] = [];
  for (let i = 1; i < points.length; i++) deltas.push(points[i].t - points[i - 1].t);
  deltas.sort((a, b) => a - b);
  return deltas[Math.floor(deltas.length / 2)] * GAP_FACTOR;
}

/** Parte la serie donde hay un hueco mayor que `maxGap`. */
export function splitAtGaps<P extends { t: number }>(points: readonly P[], maxGap: number): P[][] {
  const segments: P[][] = [];
  let current: P[] = [];
  for (const point of points) {
    const previous = current[current.length - 1];
    if (previous !== undefined && point.t - previous.t > maxGap) {
      segments.push(current);
      current = [];
    }
    current.push(point);
  }
  if (current.length > 0) segments.push(current);
  return segments;
}

const px = (n: number) => n.toFixed(1);

// --- Grafico completo -----------------------------------------------------

export type AxisSide = "left" | "right";

export interface ChartSeriesLayout {
  id: string;
  name: string;
  unit: string;
  /** 0 = Variable A, 1 = Variable B. */
  index: number;
  axis: AxisSide;
  line: string;
  area: string;
  /** Muestras sueltas (un tramo de un solo punto): sin linea que dibujar,
   *  se marcan con un punto para que no desaparezcan. */
  dots: { x: number; y: number }[];
  /** Las muestras dentro del eje X, con su posicion en px: lo que se puede
   *  marcar con un clic o recorrer con las flechas (tarea 8.4). */
  samples: PlacedSample[];
}

/** Una muestra con su posicion en pantalla. */
export interface PlacedSample {
  t: number;
  v: number;
  x: number;
  y: number;
}

export interface YAxisLayout {
  side: AxisSide;
  /** Variable cuyo color lleva el eje. null = compartido por las dos. */
  seriesIndex: number | null;
  title: string;
  ticks: { y: number; label: string }[];
}

export interface TimeChartLayout {
  plot: { left: number; top: number; width: number; height: number };
  series: ChartSeriesLayout[];
  yAxes: YAxisLayout[];
  xTicks: { x: number; label: string }[];
  /** Intervalo de tiempo que cubre el eje X (epoch ms). */
  domain: [number, number];
}

export interface TimeChartInput {
  variables: readonly ChartVariable[];
  data: Record<string, readonly ChartPoint[]>;
  width: number;
  height: number;
  /** Ancho fijo del eje X, con el borde derecho en la ultima muestra. Sin
   *  el, el eje se ajusta a los datos. */
  timeWindowMs?: number;
  /** Eje X fijo, aunque los datos cubran solo una parte. Gana sobre
   *  `timeWindowMs`. */
  timeDomain?: [number, number];
}

/**
 * Todo lo que hace falta para dibujar 1 o 2 variables contra el tiempo, o
 * null si todavia no hay ninguna muestra.
 *
 * Con dos variables de distinta unidad cada una tiene su eje Y (A a la
 * izquierda, B a la derecha). Con la misma unidad comparten uno: dos ejes
 * con escalas distintas para la misma magnitud sugeririan una comparacion
 * que no es real.
 */
export function computeTimeChart({
  variables,
  data,
  width,
  height,
  timeWindowMs,
  timeDomain,
}: TimeChartInput): TimeChartLayout | null {
  const series = variables.slice(0, 2).map((variable, index) => ({
    variable,
    index,
    points: data[variable.id] ?? [],
  }));
  const withData = series.filter((s) => s.points.length > 0);
  // Con el eje fijo se dibujan los ejes aunque todavia no haya puntos: en la
  // reproduccion, el cursor al inicio de la ventana antes de la primera
  // muestra no es "esperando datos".
  if (withData.length === 0 && timeDomain === undefined) return null;

  // Eje X
  let x0: number;
  let x1: number;
  if (timeDomain !== undefined) {
    [x0, x1] = timeDomain;
  } else {
    x1 = Math.max(...withData.map((s) => s.points[s.points.length - 1].t));
    x0 =
      timeWindowMs !== undefined ? x1 - timeWindowMs : Math.min(...withData.map((s) => s.points[0].t));
  }
  if (x0 >= x1) x0 = x1 - SECOND;

  const dual = series.length === 2 && series[0].variable.unit !== series[1].variable.unit;
  const plot = {
    left: PADDING.left,
    top: PADDING.top,
    width: Math.max(1, width - PADDING.left - (dual ? PADDING.rightDual : PADDING.right)),
    height: Math.max(1, height - PADDING.top - PADDING.bottom),
  };
  const bottom = plot.top + plot.height;
  const xScale = linearScale(x0, x1, plot.left, plot.left + plot.width);

  // Solo lo que cae en la ventana decide la escala Y. Al dibujar se agrega la
  // muestra anterior a la ventana, para que la linea entre desde el borde (el
  // clipPath del SVG recorta lo que sobra).
  const drawable = series.map(({ points }) => {
    const firstVisible = points.findIndex((p) => p.t >= x0);
    if (firstVisible === -1) return { visible: [], drawn: [] };
    return { visible: points.slice(firstVisible), drawn: points.slice(Math.max(0, firstVisible - 1)) };
  });

  // Ejes Y
  const groups: { side: AxisSide; members: number[] }[] = dual
    ? [
        { side: "left", members: [0] },
        { side: "right", members: [1] },
      ]
    : [{ side: "left", members: series.map((s) => s.index) }];

  const yAxes: YAxisLayout[] = [];
  const yScaleOf: Scale[] = [];
  for (const group of groups) {
    const values = group.members.flatMap((i) => drawable[i].visible.map((p) => p.v));
    let lo = values.length > 0 ? Math.min(...values) : 0;
    let hi = values.length > 0 ? Math.max(...values) : 1;
    const pad = (hi - lo) * Y_PADDING;
    [lo, hi] = [lo - pad, hi + pad];
    const nice = niceScale(lo, hi);
    const yScale = linearScale(nice.min, nice.max, bottom, plot.top);
    for (const i of group.members) yScaleOf[i] = yScale;

    const only = group.members.length === 1 ? series[group.members[0]].variable : null;
    yAxes.push({
      side: group.side,
      seriesIndex: dual ? group.members[0] : null,
      // Un eje por variable lleva su nombre; compartido, solo la unidad (los
      // nombres estan en la leyenda).
      title: only ? `${only.name} [${only.unit}]` : `[${series[0].variable.unit}]`,
      ticks: nice.ticks.map((v) => ({ y: yScale(v), label: formatTick(v, nice.step) })),
    });
  }

  // Trazados
  const layouts: ChartSeriesLayout[] = series.map(({ variable, index, points }) => {
    const yScale = yScaleOf[index];
    const segments = splitAtGaps(drawable[index].drawn, gapThreshold(points));
    const lines: string[] = [];
    const areas: string[] = [];
    const dots: { x: number; y: number }[] = [];
    for (const segment of segments) {
      const coords = segment.map((p) => [xScale(p.t), yScale(p.v)] as const);
      if (coords.length === 1) {
        dots.push({ x: coords[0][0], y: coords[0][1] });
        continue;
      }
      const path = coords.map(([x, y], i) => `${i === 0 ? "M" : "L"} ${px(x)} ${px(y)}`).join(" ");
      lines.push(path);
      const firstX = px(coords[0][0]);
      const lastX = px(coords[coords.length - 1][0]);
      areas.push(`M ${firstX} ${px(bottom)} ${path.replace(/^M/, "L")} L ${lastX} ${px(bottom)} Z`);
    }
    const samples = drawable[index].visible
      .filter((p) => p.t <= x1)
      .map((p) => ({ t: p.t, v: p.v, x: xScale(p.t), y: yScale(p.v) }));
    return {
      id: variable.id,
      name: variable.name,
      unit: variable.unit,
      index,
      axis: dual && index === 1 ? "right" : "left",
      line: lines.join(" "),
      area: areas.join(" "),
      dots,
      samples,
    };
  });

  // Marcas del eje X
  const maxTicks = Math.max(2, Math.floor(plot.width / X_TICK_MIN_PX));
  const time = timeTicks(x0, x1, maxTicks);
  const xTicks = time.ticks.map((t) => ({
    x: xScale(t),
    label: formatClock(t, time.step < MINUTE),
  }));

  return { plot, series: layouts, yAxes, xTicks, domain: [x0, x1] };
}

// --- Variable vs. variable (X·Y) ----------------------------------------

/** Un instante en que las dos variables tienen valor. */
export interface XYPair {
  t: number;
  x: number;
  y: number;
}

/**
 * Empareja las dos series por timestamp: un par es un `t` que esta en las
 * dos. Cada muestra del servidor trae las dos variables con el mismo
 * `timestamp`, asi que coinciden exacto. Si un canal publico `null` en una
 * muestra, ese instante falta en su serie y no forma par.
 *
 * No se empareja por indice (como el prototipo): un solo `null` desfasaria
 * todos los pares siguientes sin que nada lo muestre.
 */
export function pairByTimestamp(
  xs: readonly ChartPoint[],
  ys: readonly ChartPoint[],
): XYPair[] {
  const pairs: XYPair[] = [];
  let i = 0;
  let j = 0;
  while (i < xs.length && j < ys.length) {
    const a = xs[i];
    const b = ys[j];
    if (a.t === b.t) {
      pairs.push({ t: a.t, x: a.v, y: b.v });
      i++;
      j++;
    } else if (a.t < b.t) {
      i++;
    } else {
      j++;
    }
  }
  return pairs;
}

/** Un par con su posicion en pantalla. */
export interface PlacedPair {
  t: number;
  a: number;
  b: number;
  x: number;
  y: number;
}

export interface XYAxisLayout {
  title: string;
  /** Posicion en px (x para el eje X, y para el eje Y) y etiqueta. */
  ticks: { at: number; label: string }[];
}

export interface XYChartLayout {
  plot: { left: number; top: number; width: number; height: number };
  /** Trayectoria: los pares en orden de tiempo, cortada en los huecos. */
  line: string;
  /** Pares sueltos (tramo de un solo par), marcados con un punto. */
  dots: { x: number; y: number }[];
  /** El par mas reciente, resaltado: "donde esta ahora". */
  current: { x: number; y: number };
  /** Los pares dibujados, en orden de tiempo, con su posicion en px: lo que
   *  se puede marcar (tarea 8.4). `a` y `b` son los valores de la Variable A
   *  (eje X) y B (eje Y). */
  pairs: PlacedPair[];
  xAxis: XYAxisLayout;
  yAxis: XYAxisLayout;
  /** Intervalo de tiempo de los pares dibujados (epoch ms). */
  domain: [number, number];
}

/**
 * Variable B (eje Y) en funcion de la Variable A (eje X), o null si faltan
 * variables o todavia no hay ningun par.
 *
 * Con `timeWindowMs` se dibujan solo los pares de esa ventana, terminando en
 * la ultima muestra: el mismo periodo que muestra el modo tiempo.
 */
export function computeXYChart({
  variables,
  data,
  width,
  height,
  timeWindowMs,
}: TimeChartInput): XYChartLayout | null {
  if (variables.length < 2) return null;
  const [vx, vy] = variables;
  const xs = data[vx.id] ?? [];
  const ys = data[vy.id] ?? [];
  const all = pairByTimestamp(xs, ys);
  if (all.length === 0) return null;

  const t1 = all[all.length - 1].t;
  const pairs = timeWindowMs === undefined ? all : all.filter((p) => p.t >= t1 - timeWindowMs);

  const plot = {
    left: PADDING.left,
    top: PADDING.top,
    width: Math.max(1, width - PADDING.left - PADDING.right),
    height: Math.max(1, height - PADDING.top - PADDING.bottom),
  };
  const bottom = plot.top + plot.height;

  const axisScale = (values: number[], count: number) => {
    let lo = Math.min(...values);
    let hi = Math.max(...values);
    const pad = (hi - lo) * Y_PADDING;
    [lo, hi] = [lo - pad, hi + pad];
    return niceScale(lo, hi, count);
  };
  const niceX = axisScale(
    pairs.map((p) => p.x),
    Math.max(2, Math.floor(plot.width / X_TICK_MIN_PX)),
  );
  const niceY = axisScale(pairs.map((p) => p.y), Y_TICK_TARGET);
  const xScale = linearScale(niceX.min, niceX.max, plot.left, plot.left + plot.width);
  const yScale = linearScale(niceY.min, niceY.max, bottom, plot.top);

  const lines: string[] = [];
  const dots: { x: number; y: number }[] = [];
  for (const segment of splitAtGaps(pairs, gapThreshold(all))) {
    const coords = segment.map((p) => [xScale(p.x), yScale(p.y)] as const);
    if (coords.length === 1) {
      dots.push({ x: coords[0][0], y: coords[0][1] });
      continue;
    }
    lines.push(coords.map(([x, y], i) => `${i === 0 ? "M" : "L"} ${px(x)} ${px(y)}`).join(" "));
  }

  const last = pairs[pairs.length - 1];
  return {
    plot,
    line: lines.join(" "),
    dots,
    current: { x: xScale(last.x), y: yScale(last.y) },
    pairs: pairs.map((p) => ({ t: p.t, a: p.x, b: p.y, x: xScale(p.x), y: yScale(p.y) })),
    xAxis: {
      title: `${vx.name} [${vx.unit}]`,
      ticks: niceX.ticks.map((v) => ({ at: xScale(v), label: formatTick(v, niceX.step) })),
    },
    yAxis: {
      title: `${vy.name} [${vy.unit}]`,
      ticks: niceY.ticks.map((v) => ({ at: yScale(v), label: formatTick(v, niceY.step) })),
    },
    domain: [pairs[0].t, last.t],
  };
}

// --- Punto marcado (tarea 8.4) ------------------------------------------
//
// El punto se guarda como datos (variable e instante, o solo el instante en
// X·Y) y no como posicion: asi queda sobre su muestra aunque el grafico se
// mueva (en vivo la ventana avanza) o cambie de tamano.

/** Radio en px alrededor del punto marcado en el que un clic lo borra. */
export const MARKER_HIT_RADIUS = 8;

type Plot = TimeChartLayout["plot"];

const insidePlot = (plot: Plot, x: number, y: number) =>
  x >= plot.left && x <= plot.left + plot.width && y >= plot.top && y <= plot.top + plot.height;

const distance2 = (a: { x: number; y: number }, x: number, y: number) => (a.x - x) ** 2 + (a.y - y) ** 2;

/** Un punto marcado en modo tiempo, listo para dibujar. */
export interface PlacedTimeMarker extends PlacedSample {
  variableId: string;
  name: string;
  unit: string;
  /** 0 = Variable A, 1 = Variable B. */
  seriesIndex: number;
}

/** La muestra mas cercana en pantalla a (x, y), de cualquiera de las
 *  curvas, o null si el clic cae fuera del area de dibujo o no hay muestras.
 *  La distancia es en px: con dos ejes Y, "cerca" es lo que se ve cerca. */
export function nearestTimeSample(layout: TimeChartLayout, x: number, y: number): TimeChartMarker | null {
  if (!insidePlot(layout.plot, x, y)) return null;
  let best: TimeChartMarker | null = null;
  let bestDistance = Infinity;
  for (const series of layout.series) {
    for (const sample of series.samples) {
      const d = distance2(sample, x, y);
      if (d < bestDistance) {
        bestDistance = d;
        best = { variableId: series.id, t: sample.t };
      }
    }
  }
  return best;
}

/** El par mas cercano en pantalla a (x, y), o null fuera del area de dibujo. */
export function nearestXYPair(layout: XYChartLayout, x: number, y: number): XYChartMarker | null {
  if (!insidePlot(layout.plot, x, y)) return null;
  let best: XYChartMarker | null = null;
  let bestDistance = Infinity;
  for (const pair of layout.pairs) {
    const d = distance2(pair, x, y);
    if (d < bestDistance) {
      bestDistance = d;
      best = { t: pair.t };
    }
  }
  return best;
}

/** El punto sobre su muestra, o null si la muestra no esta dibujada (fuera
 *  de la ventana, o de una variable que no se ve). */
export function placeTimeMarker(layout: TimeChartLayout, marker: TimeChartMarker): PlacedTimeMarker | null {
  const series = layout.series.find((s) => s.id === marker.variableId);
  const sample = series?.samples.find((s) => s.t === marker.t);
  if (!series || !sample) return null;
  return { ...sample, variableId: series.id, name: series.name, unit: series.unit, seriesIndex: series.index };
}

/** El par del instante marcado, o null si no esta dibujado. */
export function placeXYMarker(layout: XYChartLayout, marker: XYChartMarker): PlacedPair | null {
  return layout.pairs.find((p) => p.t === marker.t) ?? null;
}

/** Muestra anterior (-1) o siguiente (+1) con las flechas, en la curva del
 *  punto. Sin punto, la flecha izquierda marca la ultima muestra de la
 *  Variable A y la derecha la primera. En los extremos el punto se queda. */
export function stepTimeMarker(
  layout: TimeChartLayout,
  marker: TimeChartMarker | null,
  direction: -1 | 1,
): TimeChartMarker | null {
  const current = marker ? layout.series.find((s) => s.id === marker.variableId) : undefined;
  const index = current && marker ? current.samples.findIndex((s) => s.t === marker.t) : -1;
  if (current && index !== -1) {
    const next = current.samples[clampIndex(index + direction, current.samples.length)];
    return { variableId: current.id, t: next.t };
  }
  const first = layout.series.find((s) => s.samples.length > 0);
  if (!first) return null;
  const sample = direction === -1 ? first.samples[first.samples.length - 1] : first.samples[0];
  return { variableId: first.id, t: sample.t };
}

/** Par anterior o siguiente, igual que stepTimeMarker. */
export function stepXYMarker(
  layout: XYChartLayout,
  marker: XYChartMarker | null,
  direction: -1 | 1,
): XYChartMarker | null {
  const { pairs } = layout;
  if (pairs.length === 0) return null;
  const index = marker ? pairs.findIndex((p) => p.t === marker.t) : -1;
  if (index === -1) return { t: (direction === -1 ? pairs[pairs.length - 1] : pairs[0]).t };
  return { t: pairs[clampIndex(index + direction, pairs.length)].t };
}

function clampIndex(index: number, length: number): number {
  return Math.min(length - 1, Math.max(0, index));
}

/** Si un clic en (x, y) cae sobre el punto marcado: lo borra. */
export function hitsMarker(placed: { x: number; y: number }, x: number, y: number): boolean {
  return distance2(placed, x, y) <= MARKER_HIT_RADIUS ** 2;
}

// --- Etiqueta del punto ---------------------------------------------------

export const MARKER_LABEL = {
  fontSize: 11,
  lineHeight: 15,
  padX: 8,
  padY: 6,
  /** Separacion entre el punto y la etiqueta. */
  gap: 10,
  /** Ancho estimado de un caracter, en fracciones del tamano de fuente. Sin
   *  DOM no hay como medir el texto: se estima de mas para que no se salga
   *  del recuadro. */
  charWidth: 0.62,
};

/** Tamano de la etiqueta para estas lineas de texto. */
export function markerLabelSize(lines: readonly string[]): { width: number; height: number } {
  const longest = Math.max(0, ...lines.map((line) => line.length));
  return {
    width: Math.ceil(longest * MARKER_LABEL.fontSize * MARKER_LABEL.charWidth) + 2 * MARKER_LABEL.padX,
    height: lines.length * MARKER_LABEL.lineHeight + 2 * MARKER_LABEL.padY,
  };
}

/** Esquina superior izquierda de la etiqueta: a la derecha del punto si
 *  entra, si no a la izquierda; arriba si entra, si no abajo. Nunca se sale
 *  del area de dibujo (si no entra de ningun lado, se pega al borde). */
export function markerLabelPosition(
  anchor: { x: number; y: number },
  size: { width: number; height: number },
  plot: Plot,
): { x: number; y: number } {
  const right = plot.left + plot.width;
  const bottom = plot.top + plot.height;
  const { gap } = MARKER_LABEL;

  let x = anchor.x + gap;
  if (x + size.width > right) x = anchor.x - gap - size.width;
  x = Math.max(plot.left, Math.min(x, right - size.width));

  let y = anchor.y - gap - size.height;
  if (y < plot.top) y = anchor.y + gap;
  y = Math.max(plot.top, Math.min(y, bottom - size.height));

  return { x, y };
}
