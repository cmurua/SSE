// Contenido del instructivo (RF07). Vive en Markdown, un archivo por seccion y
// por idioma: src/content/help/<idioma>/<seccion>.md, con las imagenes en
// src/content/help/img/. La convencion completa esta en
// docs/manual-usuario/README.md. Es estatico: Vite lo empaqueta al compilar y
// no hay endpoint en el backend.
//
// Los nombres de archivo son los ids de seccion y van iguales en todos los
// idiomas (en/introduccion.md, pt/introduccion.md, ...).

export const HELP_SECTIONS = ["introduccion", "tiempo-real", "historicos", "glosario"] as const;
export type HelpSectionId = (typeof HELP_SECTIONS)[number];

// La seccion que se muestra en dos columnas (ver remarkGlossary.ts).
export const HELP_GLOSSARY_SECTION: HelpSectionId = "glosario";

// Idioma de respaldo: si una seccion no esta traducida se muestra en espanol.
export const HELP_FALLBACK_LANGUAGE = "es";

// `eager` deja todo en el bundle: son pocos textos y asi la pantalla no espera
// a ningun import dinamico. Las claves quedan como "/src/content/help/es/glosario.md".
const MARKDOWN_FILES = import.meta.glob<string>("/src/content/help/*/*.md", {
  query: "?raw",
  import: "default",
  eager: true,
});

// Las imagenes se importan con `?url` para que Vite las copie al build con
// hash y devuelva la URL final.
const IMAGE_FILES = import.meta.glob<string>(
  "/src/content/help/img/*.{png,jpg,jpeg,gif,svg,webp}",
  { query: "?url", import: "default", eager: true },
);

// idioma -> seccion -> markdown
export type HelpContentIndex = Record<string, Record<string, string>>;

const MARKDOWN_PATH = /\/help\/([^/]+)\/([^/]+)\.md$/;

export function indexHelpContent(files: Record<string, string>): HelpContentIndex {
  const index: HelpContentIndex = {};
  for (const [path, markdown] of Object.entries(files)) {
    const match = MARKDOWN_PATH.exec(path);
    if (!match) continue;
    const [, language, section] = match;
    (index[language] ??= {})[section] = markdown;
  }
  return index;
}

export const HELP_CONTENT = indexHelpContent(MARKDOWN_FILES);

export interface HelpSectionContent {
  markdown: string;
  // Idioma del texto devuelto: distinto del pedido cuando se uso el respaldo.
  language: string;
}

// `language` es el de i18next, que puede venir con region ("en-US").
export function getHelpSection(
  section: HelpSectionId,
  language: string,
  content: HelpContentIndex = HELP_CONTENT,
): HelpSectionContent {
  const base = language.split("-")[0].toLowerCase();
  const own = content[base]?.[section];
  if (own !== undefined) return { markdown: own, language: base };
  return {
    markdown: content[HELP_FALLBACK_LANGUAGE]?.[section] ?? "",
    language: HELP_FALLBACK_LANGUAGE,
  };
}

// Sin comentarios <!-- --> ni bloques de codigo: un `# ...` dentro de un
// bloque de codigo (por ejemplo, un comentario de bash) no es un titulo.
export function stripCommentsAndCode(markdown: string): string {
  return markdown
    .replace(/<!--[\s\S]*?-->/g, "")
    .replace(/^(```|~~~)[\s\S]*?^\1/gm, "")
    .trim();
}

// El titulo `#` de la seccion, que es el nombre de su pestana. Sale del .md y
// no de i18n para que se traduzca junto con el contenido. Si el archivo no
// tiene titulo (el test de helpContent lo impide) devuelve undefined.
export function getHelpSectionTitle(markdown: string): string | undefined {
  const match = /^#[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$/m.exec(stripCommentsAndCode(markdown));
  return match?.[1];
}

// Las imagenes se escriben en el Markdown como `../img/<archivo>`, relativas al
// .md, para que la misma ruta funcione en pandoc (manual PDF, tarea 6.6) y en
// la vista previa de GitHub. En el navegador esa ruta no existe: se cambia por
// la URL que genero Vite. Devuelve undefined si no es una imagen del
// instructivo o si el archivo no esta en img/. No se acepta `img/<archivo>`:
// relativa al .md apuntaria a es/img/, que en el PDF no existe.
const IMAGE_PATH = /^\.\.\/img\/([^/]+)$/;

export function resolveHelpImage(
  src: string,
  images: Record<string, string> = IMAGE_FILES,
): string | undefined {
  const match = IMAGE_PATH.exec(src);
  if (!match) return undefined;
  return images[`/src/content/help/img/${match[1]}`];
}
