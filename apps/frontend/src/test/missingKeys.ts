// Registro de las claves de i18n que no existen en ningun idioma (ni en el de
// respaldo). Sin este control i18next muestra la clave tal cual
// ("viewer.mode.time") y el test que renderiza esa pantalla pasa igual.
// Lo engancha src/test/setup.ts antes de cada test.
import i18n from "@/i18n";

let missing: string[] = [];

/** Empieza a registrar las claves faltantes. i18next llama a
 *  parseMissingKeyHandler solo si la clave no esta en el idioma pedido ni en
 *  el de respaldo, asi que una traduccion incompleta (que cae en espanol) no
 *  cuenta: de eso se ocupa src/i18n/locales.test.ts. */
export function trackMissingKeys(): void {
  i18n.options.appendNamespaceToMissingKey = true;
  i18n.options.parseMissingKeyHandler = (key: string) => {
    missing.push(key);
    return key;
  };
}

/** Las claves faltantes pedidas desde la ultima llamada, sin repetir. */
export function takeMissingKeys(): string[] {
  const keys = [...new Set(missing)];
  missing = [];
  return keys;
}
