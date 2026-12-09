// Logica del panel de valor instantaneo y de la franja de la operacion
// (tareas 3.7 y 5.3): formato de valores y horas, ultimo valor de cada
// variable y estadisticas de una serie. Funciones puras, separadas de los
// componentes para probarlas sin renderizar. No dependen de donde salen los
// datos (WebSocket o REST): las usan Tiempo Real y el historico.
import type { ChartPoint } from "@/components/charts/types";

// El formato de valores y horas lo comparte el grafico (etiqueta del punto
// marcado, tarea 8.4), que no puede importar de una feature: vive en
// components/charts/format.ts y se reexporta aca.
export { formatTime, formatValue } from "@/components/charts/format";

function pad(n: number): string {
  return String(n).padStart(2, "0");
}

/** "01:02:03". Las operaciones de mas de un dia siguen sumando horas. */
export function formatDuration(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  return `${pad(Math.floor(total / 3600))}:${pad(Math.floor((total % 3600) / 60))}:${pad(total % 60)}`;
}

/** Valor que muestra el panel para una variable. */
export interface InstantValue {
  value: number;
  t: number;
  /** false = la muestra que se esta mirando no trajo dato para esta
   *  variable (el canal publico null) y `value` es de una muestra anterior. */
  current: boolean;
}

/**
 * Ultimo valor de una serie. El buffer no guarda los `null`, asi que el
 * ultimo punto puede ser de una muestra anterior a la ultima recibida; en
 * ese caso se avisa en vez de mostrarlo como si fuera actual.
 */
export function latestValue(
  points: readonly ChartPoint[] | undefined,
  lastSampleAt: number | null,
): InstantValue | null {
  const last = points?.[points.length - 1];
  if (last === undefined) return null;
  return { value: last.v, t: last.t, current: lastSampleAt === null || last.t >= lastSampleAt };
}

export interface WindowStats {
  min: number;
  max: number;
  mean: number;
}

/** Minimo, maximo y promedio de los puntos de una serie: en Tiempo Real, la
 *  ventana de 5 minutos. */
export function windowStats(points: readonly ChartPoint[] | undefined): WindowStats | null {
  if (points === undefined || points.length === 0) return null;
  let min = Infinity;
  let max = -Infinity;
  let sum = 0;
  for (const { v } of points) {
    if (v < min) min = v;
    if (v > max) max = v;
    sum += v;
  }
  return { min, max, mean: sum / points.length };
}
