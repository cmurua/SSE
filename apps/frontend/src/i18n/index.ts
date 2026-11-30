// Setup de i18next (ADR 0008): espanol, ingles y portugues, con el espanol
// por defecto y como respaldo. Los textos estan en locales/<idioma>/, un
// archivo por funcionalidad (ver resources.ts).
import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import {
  DEFAULT_LANGUAGE,
  LANGUAGES,
  type Language,
  detectLanguage,
  readLanguageSources,
  storeLanguage,
} from "./languages";
import { NAMESPACES, RESOURCES } from "./resources";

// <html lang> sigue al idioma de la interfaz: lo usan los lectores de
// pantalla para la pronunciacion y el navegador para la separacion en silabas
// y la oferta de traduccion automatica.
function syncDocumentLanguage(language: string): void {
  if (typeof document !== "undefined") document.documentElement.lang = language;
}

i18n.on("languageChanged", syncDocumentLanguage);

i18n.use(initReactI18next).init({
  resources: RESOURCES,
  lng: detectLanguage(readLanguageSources()),
  fallbackLng: DEFAULT_LANGUAGE,
  supportedLngs: LANGUAGES,
  ns: NAMESPACES,
  defaultNS: "common",
  interpolation: { escapeValue: false },
});

/** Cambia el idioma y lo guarda como preferencia del usuario. Es lo que usa
 *  el selector de idioma; el que se detecta al cargar no se guarda, asi un
 *  cambio de idioma del navegador sigue aplicandose mientras el usuario no
 *  elija uno. */
export function setLanguage(language: Language): Promise<unknown> {
  storeLanguage(language);
  return i18n.changeLanguage(language);
}

export default i18n;
