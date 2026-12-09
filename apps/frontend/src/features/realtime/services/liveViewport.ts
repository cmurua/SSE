// Que tramo muestra el grafico en vivo. Sin React, para probarlo sin
// renderizar.
//
// - Ventana (tarea 8.1): cuanto tiempo hacia atras, de 10 s a 5 min.
// - Vista (tarea 8.2): siguiendo el vivo, con el borde derecho en la ultima
//   muestra, o detenida en un instante (`endAt`) que se elige con la barra de
//   desplazamiento. Detenida, el grafico no se mueve aunque lleguen muestras;
//   el buffer las sigue guardando y descarta las de hace mas de 5 min, asi
//   que la vista se corre lo justo para no quedar afuera de lo guardado.
import type { TFunction } from "i18next";
import type { ChartPoint } from "@/components/charts/types";

/** Opciones del selector, de la mas corta a la mas larga. La mas larga es lo
 *  que guarda el buffer (REALTIME_WINDOW_MS): no se puede mostrar mas de lo
 *  que hay. */
export const LIVE_WINDOWS_MS = [10_000, 30_000, 60_000, 120_000, 300_000] as const;

export type LiveWindowMs = (typeof LIVE_WINDOWS_MS)[number];

/** La de siempre: los 5 minutos que guarda el buffer. */
export const DEFAULT_LIVE_WINDOW_MS: LiveWindowMs = 300_000;

/** Como se nombra una ventana: en segundos si dura menos de un minuto, si no
 *  en minutos ("10 s", "2 min"). */
export function liveWindowUnit(ms: number): { unit: "seconds" | "minutes"; value: number } {
  return ms < 60_000 ? { unit: "seconds", value: ms / 1000 } : { unit: "minutes", value: ms / 60_000 };
}

/** Texto de la ventana en el idioma de `t`, para el selector y para el
 *  subtitulo del PNG. */
export function liveWindowText(t: TFunction, ms: number): string {
  const { unit, value } = liveWindowUnit(ms);
  return t(`realtime:window.${unit}`, { value });
}

// --- Vista: siguiendo el vivo o detenida (tarea 8.2) ----------------------

export type LiveView = { follow: true } | { follow: false; endAt: number };

export const FOLLOW_LIVE: LiveView = { follow: true };

/** Lo guardado de las series que se ven, de la muestra mas vieja a la mas
 *  nueva (epoch ms). Es el riel de la barra. */
export interface TimeSpan {
  start: number;
  end: number;
}

/** Cerca del extremo derecho cuenta como el extremo: con una muestra por
 *  segundo, arrastrar hasta "casi el final" es volver al vivo. */
const FOLLOW_TOLERANCE_MS = 1000;

/** El tramo que cubren las series `ids`, o null si no tienen muestras. */
export function dataSpan(
  series: Record<string, readonly ChartPoint[]>,
  ids: readonly string[],
): TimeSpan | null {
  let start = Infinity;
  let end = -Infinity;
  for (const id of ids) {
    const points = series[id];
    if (!points || points.length === 0) continue;
    start = Math.min(start, points[0].t);
    end = Math.max(end, points[points.length - 1].t);
  }
  return Number.isFinite(start) ? { start, end } : null;
}

/** Hay mas guardado que lo que entra en la ventana: la barra se puede mover. */
export function canScroll(span: TimeSpan | null, windowMs: number): span is TimeSpan {
  return span !== null && span.end - span.start > windowMs;
}

/** Si la vista sigue el vivo. Sin nada para recorrer, siempre. */
export function isFollowing(view: LiveView, span: TimeSpan | null, windowMs: number): boolean {
  return view.follow || !canScroll(span, windowMs);
}

/** Borde derecho del grafico (epoch ms), o null sin muestras. Detenida, el
 *  `endAt` elegido, corrido lo justo para que la ventana no empiece antes de
 *  la muestra mas vieja. */
export function viewEnd(view: LiveView, span: TimeSpan | null, windowMs: number): number | null {
  if (span === null) return null;
  if (view.follow || !canScroll(span, windowMs)) return span.end;
  return clamp(view.endAt, span.start + windowMs, span.end);
}

/** La vista con el borde derecho en `endAt` (barra o teclado). Llevarla al
 *  extremo derecho vuelve a seguir el vivo. */
export function scrollTo(endAt: number, span: TimeSpan | null, windowMs: number): LiveView {
  if (!canScroll(span, windowMs)) return FOLLOW_LIVE;
  const end = clamp(endAt, span.start + windowMs, span.end);
  return end >= span.end - FOLLOW_TOLERANCE_MS ? FOLLOW_LIVE : { follow: false, endAt: end };
}

/** La vista al cambiar de ventana: detenida, conserva el borde derecho,
 *  recortado a lo guardado. */
export function withWindow(view: LiveView, span: TimeSpan | null, windowMs: number): LiveView {
  return view.follow ? FOLLOW_LIVE : scrollTo(view.endAt, span, windowMs);
}

/**
 * La vista despues de una tecla en la barra, como un input type="range":
 * flechas un decimo de la ventana, Re Pag / Av Pag una ventana entera, Inicio
 * a lo mas viejo y Fin de vuelta al vivo. null si la tecla no es de la barra
 * o no hay nada para recorrer.
 */
export function scrollKey(
  key: string,
  view: LiveView,
  span: TimeSpan | null,
  windowMs: number,
): LiveView | null {
  if (!canScroll(span, windowMs)) return null;
  const end = viewEnd(view, span, windowMs)!;
  const step = windowMs / 10;
  switch (key) {
    case "ArrowLeft":
    case "ArrowDown":
      return scrollTo(end - step, span, windowMs);
    case "ArrowRight":
    case "ArrowUp":
      return scrollTo(end + step, span, windowMs);
    case "PageDown":
      return scrollTo(end - windowMs, span, windowMs);
    case "PageUp":
      return scrollTo(end + windowMs, span, windowMs);
    case "Home":
      return scrollTo(span.start + windowMs, span, windowMs);
    case "End":
      return FOLLOW_LIVE;
    default:
      return null;
  }
}

/** Manija de la barra, en % del riel: mide lo que la ventana ocupa de lo
 *  guardado. Sin nada para recorrer ocupa todo el riel. */
export function scrollbarThumb(
  span: TimeSpan | null,
  windowMs: number,
  end: number | null,
): { left: number; width: number } {
  if (!canScroll(span, windowMs) || end === null) return { left: 0, width: 100 };
  const total = span.end - span.start;
  const width = (windowMs / total) * 100;
  const left = clamp(((end - windowMs - span.start) / total) * 100, 0, 100 - width);
  return { left, width };
}

/** Instante del riel en una posicion (0 = izquierda, 1 = derecha). */
export function timeAtFraction(span: TimeSpan, fraction: number): number {
  return span.start + clamp(fraction, 0, 1) * (span.end - span.start);
}

/** Las series hasta `end`, para la vista detenida: lo posterior no se dibuja
 *  ni decide la escala Y. La anterior a la ventana queda, para que la linea
 *  entre desde el borde. */
export function seriesUpTo(
  series: Record<string, ChartPoint[]>,
  ids: readonly string[],
  end: number,
): Record<string, ChartPoint[]> {
  const out: Record<string, ChartPoint[]> = {};
  for (const id of ids) {
    const points = series[id];
    if (!points) continue;
    const last = points.length - 1;
    out[id] = last >= 0 && points[last].t <= end ? points : points.filter((p) => p.t <= end);
  }
  return out;
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}
