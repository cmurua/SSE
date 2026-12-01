// Que muestra SermoIndicator para cada estado del reactor. Solo el estado
// ("EN OPERACION", "DETENIDO"...): el nombre de la senal (SERMO) no le dice
// nada a quien no conoce el reactor, asi que no se muestra. Aparte del
// componente para poder probarlo sin renderizar y para que el .tsx solo
// exporte componentes (Fast Refresh de Vite).
import type { ReactorStateSnapshot } from "@/store/reactorStateStore";

export type SermoTone = "on" | "off" | "lost" | "pending";

export interface SermoIndicatorModel {
  tone: SermoTone;
  statusKey: string;
  /** Tooltip: en "sin conexion", la causa. */
  hintKey: string;
  /** Pulsa solo con senal en vivo: un punto quieto dice "no hay datos". */
  pulse: boolean;
}

/** Que mostrar para cada estado. Separado del componente para poder
 *  probarlo sin renderizar. */
export function describeSermo(
  snapshot: Pick<ReactorStateSnapshot, "view" | "connection">,
): SermoIndicatorModel {
  switch (snapshot.view) {
    case "operating":
      return {
        tone: "on",
        statusKey: "sermo.status.operating",
        hintKey: "sermo.hint.operating",
        pulse: true,
      };
    case "stopped":
      return {
        tone: "off",
        statusKey: "sermo.status.stopped",
        hintKey: "sermo.hint.stopped",
        pulse: true,
      };
    case "disconnected":
      return {
        tone: "lost",
        statusKey: "sermo.status.disconnected",
        // Con el WebSocket abierto, lo que falta es la senal MQTT del reactor
        // (source_connected: false); si no, es el servidor el que no responde.
        hintKey:
          snapshot.connection === "open" ? "sermo.hint.signalLost" : "sermo.hint.serverLost",
        pulse: false,
      };
    case "loading":
      return {
        tone: "pending",
        statusKey: "sermo.status.connecting",
        hintKey: "sermo.hint.connecting",
        pulse: false,
      };
  }
}
