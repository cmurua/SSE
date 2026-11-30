// Calculos de la grilla de OperationStrip. Aparte del componente para poder
// probarlos sin renderizar y para que el .tsx solo exporte componentes (Fast
// Refresh de Vite).

/** Columnas de la grilla en escritorio: una por casillero, 1.4fr los anchos
 *  y 1fr el resto. */
export function stripColumns(tiles: readonly { wide?: boolean }[]): string {
  return tiles.map((tile) => (tile.wide ? "1.4fr" : "1fr")).join(" ");
}
