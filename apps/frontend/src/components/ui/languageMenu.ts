// Teclado del menu de idiomas (LanguageSelector, variante "menu"), aparte del
// componente para probarlo sin navegador. Sigue el patron "menu button" de
// WAI-ARIA: las flechas recorren las opciones en ciclo, Inicio y Fin van a la
// primera y a la ultima.

/** Opcion que tiene que recibir el foco al apretar `key` con el menu abierto,
 *  o null si la tecla no mueve el foco. */
export function menuKeyTarget(key: string, active: number, count: number): number | null {
  if (count === 0) return null;
  switch (key) {
    case "ArrowDown":
      return (active + 1) % count;
    case "ArrowUp":
      return (active - 1 + count) % count;
    case "Home":
      return 0;
    case "End":
      return count - 1;
    default:
      return null;
  }
}

/** Teclas que abren el menu desde el boton. Enter y Espacio no hacen falta:
 *  ya disparan el clic del boton. */
export const MENU_OPEN_KEYS: readonly string[] = ["ArrowDown", "ArrowUp"];
