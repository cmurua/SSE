// Punto marcado en el grafico (tarea 8.4), del lado de la pagina. El grafico
// es controlado: la pagina guarda el punto y decide cuando deja de valer.
// Tiempo Real y el historico comparten estas reglas; lo que cambia es que
// les pasa cada uno (ventana visible o ventana de analisis, cursor).
//
// - El punto es de un grafico: con otro modo, otras variables u otra
//   operacion se borra (`scope`).
// - Fuera del tramo que se mira (`range`) se borra. En vivo, el tramo es la
//   ventana visible: el punto avanza con el grafico hasta salir por la
//   izquierda.
// - En el historico las series vienen reducidas y al mover la ventana cambian
//   los instantes: el punto pasa a la muestra mas cercana (`snapTo`) en lugar
//   de perderse.
// - En la reproduccion, un punto adelante del cursor se guarda pero no se
//   muestra hasta que el cursor lo alcanza (`shownUntil`).
//
// Funciones puras: la pagina guarda lo que devuelve `resolveMarker`.
import { isTimeMarker, type ChartMarker, type ChartMode, type ChartPoint } from "@/components/charts/types";

/** Un punto con el grafico al que pertenece. */
export interface ScopedMarker {
  scope: string;
  marker: ChartMarker;
}

/** Identifica un grafico: el modo, las variables en orden y la operacion. */
export function markerScope(
  mode: ChartMode,
  variableIds: readonly string[],
  operationId: string | null = null,
): string {
  return JSON.stringify([mode, variableIds, operationId]);
}

export interface MarkerContext {
  /** El grafico de ahora (`markerScope`). */
  scope: string;
  /** Instantes que puede ocupar el punto (epoch ms, inclusive). null = no
   *  hay nada a la vista: el punto se borra. */
  range: readonly [number, number] | null;
  /** Series con las que reubicar el punto si su instante ya no esta. */
  snapTo?: {
    series: Record<string, readonly ChartPoint[]>;
    /** Las variables del grafico, en orden (A, B). */
    variableIds: readonly string[];
  };
  /** Hasta donde esta dibujado el grafico: despues, el punto no se muestra. */
  shownUntil?: number;
}

export interface ResolvedMarker {
  /** Lo que hay que guardar. Es `saved` mismo si no cambio, para que la
   *  pagina lo compare por referencia. */
  stored: ScopedMarker | null;
  /** Lo que se le pasa al grafico. */
  shown: ChartMarker | null;
}

const NONE: ResolvedMarker = { stored: null, shown: null };

const inRange = (t: number, [from, to]: readonly [number, number]) => t >= from && t <= to;

/** Lo que queda del punto guardado en el grafico de ahora. */
export function resolveMarker(saved: ScopedMarker | null, context: MarkerContext): ResolvedMarker {
  if (saved === null || saved.scope !== context.scope) return NONE;
  const { range } = context;
  if (range === null || !inRange(saved.marker.t, range)) return NONE;

  let marker: ChartMarker | null = saved.marker;
  if (context.snapTo) {
    marker = snapMarker(marker, context.snapTo.series, context.snapTo.variableIds);
    if (marker === null || !inRange(marker.t, range)) return NONE;
  }
  const stored = sameMarker(marker, saved.marker) ? saved : { scope: saved.scope, marker };
  const hidden = context.shownUntil !== undefined && marker.t > context.shownUntil;
  return { stored, shown: hidden ? null : stored.marker };
}

function sameMarker(a: ChartMarker, b: ChartMarker): boolean {
  if (a.t !== b.t) return false;
  if (isTimeMarker(a) && isTimeMarker(b)) return a.variableId === b.variableId;
  return !isTimeMarker(a) && !isTimeMarker(b);
}

/**
 * El punto sobre la muestra mas cercana en el tiempo, o null si no hay
 * ninguna. En modo tiempo, una muestra de su variable; en X·Y, un instante
 * en que las dos variables tienen valor (como arma los pares el grafico).
 * Si su instante esta, queda igual.
 */
export function snapMarker(
  marker: ChartMarker,
  series: Record<string, readonly ChartPoint[]>,
  variableIds: readonly string[],
): ChartMarker | null {
  if (isTimeMarker(marker)) {
    const times = (series[marker.variableId] ?? []).map((p) => p.t);
    const t = nearestTime(times, marker.t);
    return t === null ? null : { variableId: marker.variableId, t };
  }
  if (variableIds.length < 2) return null;
  const t = nearestTime(sharedTimes(series[variableIds[0]] ?? [], series[variableIds[1]] ?? []), marker.t);
  return t === null ? null : { t };
}

/** Instantes que estan en las dos series (ordenadas por `t`). */
function sharedTimes(xs: readonly ChartPoint[], ys: readonly ChartPoint[]): number[] {
  const times: number[] = [];
  let i = 0;
  let j = 0;
  while (i < xs.length && j < ys.length) {
    if (xs[i].t === ys[j].t) {
      times.push(xs[i].t);
      i++;
      j++;
    } else if (xs[i].t < ys[j].t) {
      i++;
    } else {
      j++;
    }
  }
  return times;
}

/** El de `times` (ordenados) mas cercano a `t`; a igual distancia, el
 *  anterior. null si no hay ninguno. */
function nearestTime(times: readonly number[], t: number): number | null {
  if (times.length === 0) return null;
  let lo = 0;
  let hi = times.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (times[mid] < t) lo = mid + 1;
    else hi = mid;
  }
  if (lo === 0) return times[0];
  if (lo === times.length) return times[times.length - 1];
  return t - times[lo - 1] <= times[lo] - t ? times[lo - 1] : times[lo];
}
