// Idiomas de la interfaz y como se elige uno al cargar la app (ADR 0008).
// Orden de deteccion: la preferencia guardada, despues los idiomas del
// navegador y por ultimo el espanol.

export const LANGUAGES = ["es", "en", "pt"] as const;
export type Language = (typeof LANGUAGES)[number];

// Nombre de cada idioma en ese mismo idioma, como se muestra en el selector
// (tarea 7.2). No se traduce: quien no entiende el idioma actual tiene que
// poder reconocer el suyo.
export const LANGUAGE_NAMES: Record<Language, string> = {
  es: "Español",
  en: "English",
  pt: "Português",
};

// Idioma por defecto y de respaldo: el de las claves de referencia.
export const DEFAULT_LANGUAGE: Language = "es";

// La preferencia va en localStorage y no en sessionStorage: tiene que
// sobrevivir a la redireccion al login de CAS, que sale del sitio y vuelve.
export const LANGUAGE_STORAGE_KEY = "sse.language";

/** Idioma soportado de una etiqueta BCP 47 ("pt-BR" -> "pt"), o null. */
export function toLanguage(tag: string | null | undefined): Language | null {
  if (!tag) return null;
  const base = tag.trim().split(/[-_]/)[0].toLowerCase();
  return (LANGUAGES as readonly string[]).includes(base) ? (base as Language) : null;
}

export interface LanguageSources {
  // Lo que haya en localStorage, sin validar.
  stored: string | null;
  // navigator.languages, en orden de preferencia.
  browser: readonly string[];
}

export function detectLanguage({ stored, browser }: LanguageSources): Language {
  const saved = toLanguage(stored);
  if (saved) return saved;
  for (const tag of browser) {
    const language = toLanguage(tag);
    if (language) return language;
  }
  return DEFAULT_LANGUAGE;
}

// Se mira `window` y no `navigator`: Node define `navigator` (con su propio
// idioma) y los tests, que corren en Node, quedarian en otro idioma.
function hasWindow(): boolean {
  return typeof window !== "undefined";
}

export function readLanguageSources(): LanguageSources {
  if (!hasWindow()) return { stored: null, browser: [] };
  const { languages, language } = window.navigator;
  return {
    stored: readStoredLanguage(),
    browser: languages?.length ? languages : [language].filter(Boolean),
  };
}

// localStorage puede tirar error (almacenamiento bloqueado por el usuario o
// por el navegador): en ese caso se sigue sin preferencia guardada.
function readStoredLanguage(): string | null {
  try {
    return window.localStorage.getItem(LANGUAGE_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function storeLanguage(language: Language): void {
  if (!hasWindow()) return;
  try {
    window.localStorage.setItem(LANGUAGE_STORAGE_KEY, language);
  } catch {
    // Sin almacenamiento la eleccion dura hasta recargar la pagina.
  }
}
