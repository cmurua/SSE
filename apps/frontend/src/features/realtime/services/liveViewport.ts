// Ventana visible del grafico en vivo (tarea 8.1): cuanto tiempo hacia atras
// muestra, hasta la ultima muestra. Sin React, para probarlo sin renderizar.
import type { TFunction } from "i18next";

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
