// Que aviso mostrar cuando falla una exportacion (ExportButtons).
import { ApiError } from "@/services/api/httpClient";

export type ExportKind = "png" | "csv";

/** Que fallo, para elegir el aviso. `csvBusy`: el backend rechazo la tabla
 *  porque la persona ya tiene el maximo de descargas en curso (429, ver
 *  app/domains/exports/limits.py en el backend). No es un error: alcanza
 *  con esperar a que terminen. */
export type ExportFailure = ExportKind | "csvBusy";

/** Status con el que el backend rechaza una descarga pasado el tope. */
const TOO_MANY_DOWNLOADS = 429;

export function exportFailure(kind: ExportKind, error: unknown): ExportFailure {
  if (kind === "csv" && error instanceof ApiError && error.status === TOO_MANY_DOWNLOADS) {
    return "csvBusy";
  }
  return kind;
}
