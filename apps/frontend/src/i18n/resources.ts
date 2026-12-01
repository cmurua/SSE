// Textos de la interfaz: un archivo por idioma y por funcionalidad, en
// locales/<idioma>/<namespace>.json. Se cargan todos al compilar (son pocos
// y asi ninguna pantalla espera un import dinamico).
import type { Resource, ResourceLanguage } from "i18next";

// `variables`: nombres de las senales del catalogo y de sus grupos, por id
// (tarea 7.4). Se aplican al cargar el catalogo (i18n/variableNames.ts).
export const NAMESPACES = [
  "common",
  "auth",
  "home",
  "realtime",
  "historicals",
  "help",
  "about",
  "variables",
] as const;
export type Namespace = (typeof NAMESPACES)[number];

const FILES = import.meta.glob<ResourceLanguage[string]>("./locales/*/*.json", {
  import: "default",
  eager: true,
});

const LOCALE_PATH = /\/locales\/([^/]+)\/([^/]+)\.json$/;

/** idioma -> namespace -> claves, a partir de las rutas de los archivos. */
export function indexResources(files: Record<string, ResourceLanguage[string]>): Resource {
  const resources: Resource = {};
  for (const [path, data] of Object.entries(files)) {
    const match = LOCALE_PATH.exec(path);
    if (!match) continue;
    const [, language, namespace] = match;
    (resources[language] ??= {})[namespace] = data;
  }
  return resources;
}

export const RESOURCES = indexResources(FILES);
