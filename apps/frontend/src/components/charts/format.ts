// Formato de valores y horas del visor: lo usan el panel de valor
// instantaneo, la franja de la operacion y la etiqueta del punto marcado en
// el grafico (tarea 8.4). Vive aca y no en features/operation-viewer porque
// el grafico no puede importar de una feature; el visor lo reexporta desde
// services/instantValues.

/**
 * Un valor medido, segun su magnitud: notacion cientifica por encima de 1e5
 * y por debajo de 1e-3 (1.03e5, 5e-4); si no, unas 4 cifras significativas
 * con decimales fijos por magnitud (1032, 482.1, 48.30, 5.007, 0.2500), para
 * que el numero no cambie de ancho mientras se actualiza.
 */
export function formatValue(value: number): string {
  if (!Number.isFinite(value)) return "—";
  const magnitude = Math.abs(value);
  if (magnitude === 0) return "0";
  if (magnitude >= 1e5 || magnitude < 1e-3) {
    const [mantissa, exponent] = value.toExponential().split("e");
    return `${Number(Number(mantissa).toPrecision(3))}e${Number(exponent)}`;
  }
  const decimals =
    magnitude >= 1000 ? 0 : magnitude >= 100 ? 1 : magnitude >= 10 ? 2 : magnitude >= 1 ? 3 : 4;
  return value.toFixed(decimals);
}

function pad(n: number): string {
  return String(n).padStart(2, "0");
}

/** Hora local del navegador, "14:03:27". */
export function formatTime(t: number): string {
  const date = new Date(t);
  return `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}
