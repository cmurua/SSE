// Logica de RealtimePage sin React. Aparte del componente para poder
// probarla sin renderizar y para que la pagina solo exporte componentes
// (Fast Refresh de Vite).
import type { TFunction } from "i18next";
import type { ChartMode } from "@/components/charts/types";
import { formatTime } from "@/features/operation-viewer/services/instantValues";
import {
  markerScope,
  type MarkerContext,
} from "@/features/operation-viewer/services/chartMarker";
import type { ExportWindow } from "@/features/operation-viewer/services/exportFileName";
import { parseTimestamp } from "@/features/operation-viewer/services/samples";
import type { ReactorView } from "@/store/reactorStateStore";
import type { DataFreshness } from "./dataFreshness";

export type RealtimeScreen = "available" | "unavailable" | "unknown" | "loading";

/** Que pantalla corresponde a cada estado del reactor. Separado del
 *  componente para poder probarlo sin renderizar. */
export function realtimeScreen(view: ReactorView): RealtimeScreen {
  switch (view) {
    case "operating":
      return "available";
    case "stopped":
      return "unavailable";
    // Sin conexion no se sabe si el reactor opera: no se habilita el modulo,
    // pero tampoco se dice que el reactor esta detenido.
    case "disconnected":
      return "unknown";
    case "loading":
      return "loading";
  }
}

/** Operacion a la que conectar el stream de muestras. Sale del ultimo estado
 *  recibido y no de `view`: si reactor.state se corta un instante (`view`
 *  pasa a "disconnected"), el stream de muestras sigue vivo y no hay que
 *  cerrarlo ni perder el buffer. Si la operacion termino, el servidor ya
 *  corta con 4409 por su lado. */
export function streamOperationId(state: { sermo: boolean; operation_id: string | null } | null) {
  return state?.sermo ? state.operation_id : null;
}

/** Inicio de la operacion en curso. Con SERMO encendido, `updated_at` es el
 *  instante con que el backend abrio la operacion (ver `updated_at` en
 *  docs/architecture/websocket-protocol.md); con SERMO apagado no hay
 *  operacion. */
export function operationStartedAt(state: { sermo: boolean; updated_at: string } | null) {
  return state?.sermo ? state.updated_at : null;
}

/** Ventana que muestra el grafico en vivo, en segundos desde el inicio de la
 *  operacion: los ultimos `windowMs` hasta la ultima muestra, sin empezar
 *  antes de la operacion. null si falta el inicio o todavia no hay muestras
 *  (el nombre del PNG va sin ventana). */
export function liveExportWindow(
  startedAt: string | null,
  lastSampleAt: number | null,
  windowMs: number,
): ExportWindow | null {
  if (startedAt === null || lastSampleAt === null) return null;
  const started = parseTimestamp(startedAt);
  if (!Number.isFinite(started)) return null;
  const end = Math.max(0, (lastSampleAt - started) / 1000);
  return { start: Math.max(0, end - windowMs / 1000), end };
}

/** Mirar Tiempo Real cuenta como actividad del usuario (ADR 0007, D1) solo
 *  con todo esto a la vez: la pestana visible (alguien la puede estar
 *  mirando), una operacion en curso (pantalla `available`) y muestras
 *  llegando (frescura `live`). Con la operacion terminada o sin datos no hay
 *  nada en vivo que mirar. */
export function countsAsLiveViewing({
  visibility,
  screen,
  freshness,
}: {
  visibility: DocumentVisibilityState;
  screen: RealtimeScreen;
  freshness: DataFreshness;
}): boolean {
  return visibility === "visible" && screen === "available" && freshness === "live";
}

/** Titulo del grafico en vivo: el modo, y con la vista detenida (tarea 8.3)
 *  hasta que hora se esta viendo, para que el grafico quieto no se confunda
 *  con un corte de datos. `pausedAt` = borde derecho de la vista detenida,
 *  null siguiendo el vivo. */
export function liveChartTitle(t: TFunction, mode: ChartMode, pausedAt: number | null): string {
  const title = t(`common:viewer.mode.${mode}`);
  if (pausedAt === null) return title;
  return `${title} · ${t("realtime:scroll.viewingUntil", { time: formatTime(pausedAt) })}`;
}

/** Reglas del punto marcado en vivo (tarea 8.4). El punto es de la
 *  operacion, el modo y las variables: cambiar cualquiera lo borra. Mientras
 *  cae en la ventana visible (que termina en `end`, la ultima muestra o el
 *  borde de la vista detenida) se queda sobre su muestra y avanza con el
 *  grafico; cuando sale por la izquierda se borra. Marcarlo no detiene la
 *  vista. */
export function liveMarkerContext({
  operationId,
  mode,
  variableIds,
  end,
  windowMs,
}: {
  operationId: string | null;
  mode: ChartMode;
  variableIds: readonly string[];
  end: number | null;
  windowMs: number;
}): MarkerContext {
  return {
    scope: markerScope(mode, variableIds, operationId),
    range: end === null ? null : [end - windowMs, end],
  };
}
