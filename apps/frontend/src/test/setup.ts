// Se ejecuta antes de cada archivo de test (vite.config.ts, test.setupFiles).
import { afterEach, beforeEach, expect } from "vitest";
import { takeMissingKeys, trackMissingKeys } from "./missingKeys";

trackMissingKeys();

beforeEach(() => {
  takeMissingKeys();
});

// Un test que pide una clave inexistente falla, aunque no la busque en el
// HTML: muestra la clave en pantalla en lugar del texto.
afterEach(() => {
  expect(takeMissingKeys(), "claves de i18n que no existen en ningun idioma").toEqual([]);
});
