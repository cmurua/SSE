// Controles sobre los archivos de idioma: que esten todos, que tengan las
// mismas claves que el espanol y que cada traduccion conserve las variables
// ({{id}}) y las etiquetas (<n>) del texto original. El espanol es la
// referencia porque es el idioma por defecto y de respaldo.
import { describe, expect, it } from "vitest";
import { DEFAULT_LANGUAGE, LANGUAGES } from "./languages";
import { NAMESPACES, RESOURCES } from "./resources";

type Tree = { [key: string]: unknown };

/** "a.b.c" -> texto, para cada hoja del arbol. */
function flatten(tree: Tree, prefix = ""): Map<string, unknown> {
  const out = new Map<string, unknown>();
  for (const [key, value] of Object.entries(tree)) {
    const path = prefix ? `${prefix}.${key}` : key;
    if (value !== null && typeof value === "object" && !Array.isArray(value)) {
      for (const [k, v] of flatten(value as Tree, path)) out.set(k, v);
    } else {
      out.set(path, value);
    }
  }
  return out;
}

function keys(language: string, namespace: string): Map<string, unknown> {
  return flatten((RESOURCES[language]?.[namespace] ?? {}) as Tree);
}

/** Variables y etiquetas de un texto, ordenadas: el orden puede cambiar al
 *  traducir. */
function tokens(text: string): string[] {
  return (text.match(/\{\{\s*[\w.]+\s*\}\}|<\/?\w+\s*\/?>/g) ?? [])
    .map((token) => token.replace(/\s+/g, ""))
    .sort();
}

const OTHER_LANGUAGES = LANGUAGES.filter((language) => language !== DEFAULT_LANGUAGE);

describe("archivos de idioma", () => {
  it.each(LANGUAGES)("%s tiene un archivo por cada namespace y ninguno de mas", (language) => {
    expect(Object.keys(RESOURCES[language] ?? {}).sort()).toEqual([...NAMESPACES].sort());
  });

  it("no hay carpetas de idiomas que la app no declara", () => {
    expect(Object.keys(RESOURCES).sort()).toEqual([...LANGUAGES].sort());
  });
});

describe.each(NAMESPACES)("claves de %s", (namespace) => {
  const reference = keys(DEFAULT_LANGUAGE, namespace);

  it.each(OTHER_LANGUAGES)("%s tiene las mismas claves que el espanol", (language) => {
    const translated = keys(language, namespace);
    const missing = [...reference.keys()].filter((key) => !translated.has(key));
    const extra = [...translated.keys()].filter((key) => !reference.has(key));
    expect({ missing, extra }).toEqual({ missing: [], extra: [] });
  });

  it.each(LANGUAGES)("en %s todos los textos son strings no vacios", (language) => {
    const empty = [...keys(language, namespace)]
      .filter(([, value]) => typeof value !== "string" || value.trim() === "")
      .map(([key]) => key);
    expect(empty).toEqual([]);
  });

  it.each(OTHER_LANGUAGES)("%s conserva las variables y etiquetas del espanol", (language) => {
    const translated = keys(language, namespace);
    const mismatched = [...reference]
      .filter(([key, text]) => {
        const other = translated.get(key);
        return typeof text === "string" && typeof other === "string"
          ? tokens(text).join() !== tokens(other).join()
          : false;
      })
      .map(([key]) => key);
    expect(mismatched).toEqual([]);
  });
});

describe("el control de claves detecta los problemas", () => {
  it("una clave que falta en otro idioma", () => {
    const es = flatten({ a: "uno", b: { c: "dos" } });
    const en = flatten({ a: "one" });
    expect([...es.keys()].filter((key) => !en.has(key))).toEqual(["b.c"]);
  });

  it("una variable que se perdio al traducir", () => {
    expect(tokens("Operacion {{id}} · <n>{{name}}</n>")).not.toEqual(tokens("Operation {{id}}"));
    expect(tokens("de <n>{{total}}</n> desde {{first}}")).toEqual(
      tokens("{{first}} of <n>{{ total }}</n>"),
    );
  });
});
