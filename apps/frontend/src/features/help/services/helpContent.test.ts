// Controla la convencion de docs/manual-usuario/README.md sobre los .md reales
// (que esten las secciones, que cada una tenga su titulo, que las imagenes
// existan) y la logica de idioma de respaldo e imagenes con datos armados.
import { describe, expect, it } from "vitest";
import {
  HELP_CONTENT,
  HELP_FALLBACK_LANGUAGE,
  HELP_SECTIONS,
  getHelpSection,
  getHelpSectionTitle,
  indexHelpContent,
  resolveHelpImage,
  stripCommentsAndCode,
} from "./helpContent";

describe("contenido del instructivo", () => {
  it("el espanol tiene las cuatro secciones", () => {
    expect(Object.keys(HELP_CONTENT[HELP_FALLBACK_LANGUAGE]).sort()).toEqual(
      [...HELP_SECTIONS].sort(),
    );
  });

  it("ningun idioma tiene archivos que no sean secciones conocidas", () => {
    for (const [language, sections] of Object.entries(HELP_CONTENT)) {
      for (const section of Object.keys(sections)) {
        expect(HELP_SECTIONS, `${language}/${section}.md`).toContain(section);
      }
    }
  });

  it("cada archivo empieza con su titulo de nivel 1 y tiene uno solo", () => {
    for (const [language, sections] of Object.entries(HELP_CONTENT)) {
      for (const [section, markdown] of Object.entries(sections)) {
        const body = stripCommentsAndCode(markdown);
        expect(body.startsWith("# "), `${language}/${section}.md`).toBe(true);
        expect(body.match(/^# /gm), `${language}/${section}.md`).toHaveLength(1);
      }
    }
  });

  it("toda imagen referenciada existe en img/", () => {
    for (const [language, sections] of Object.entries(HELP_CONTENT)) {
      for (const [section, markdown] of Object.entries(sections)) {
        for (const [, src] of markdown.matchAll(/!\[[^\]]*\]\(([^)\s]+)/g)) {
          expect(resolveHelpImage(src), `${language}/${section}.md: ${src}`).toBeDefined();
        }
      }
    }
  });
});

describe("indexHelpContent", () => {
  it("agrupa los archivos por idioma y seccion", () => {
    expect(
      indexHelpContent({
        "/src/content/help/es/glosario.md": "# Glosario",
        "/src/content/help/en/glosario.md": "# Glossary",
        "/src/content/help/es/introduccion.md": "# Introduccion",
      }),
    ).toEqual({
      es: { glosario: "# Glosario", introduccion: "# Introduccion" },
      en: { glosario: "# Glossary" },
    });
  });
});

describe("getHelpSection", () => {
  const content = {
    es: { glosario: "# Glosario", introduccion: "# Introduccion" },
    en: { glosario: "# Glossary" },
  };

  it("devuelve la seccion en el idioma pedido, sin importar la region", () => {
    expect(getHelpSection("glosario", "en-US", content)).toEqual({
      markdown: "# Glossary",
      language: "en",
    });
  });

  it("si la seccion no esta traducida, cae al espanol", () => {
    expect(getHelpSection("introduccion", "en", content)).toEqual({
      markdown: "# Introduccion",
      language: "es",
    });
    expect(getHelpSection("introduccion", "pt", content).language).toBe("es");
  });
});

describe("getHelpSectionTitle", () => {
  it("devuelve el titulo `#`, salteando comentarios y bloques de codigo", () => {
    const markdown = [
      "<!-- # nota para quien edita -->",
      "",
      "# Tiempo real ##",
      "",
      "## Seleccion de variables",
      "",
      "```bash",
      "# un comentario",
      "```",
    ].join("\n");
    expect(getHelpSectionTitle(markdown)).toBe("Tiempo real");
  });

  it("sin titulo devuelve undefined", () => {
    expect(getHelpSectionTitle("## Solo un subtitulo")).toBeUndefined();
    expect(getHelpSectionTitle("#sin espacio")).toBeUndefined();
  });

  it("todas las secciones reales tienen titulo", () => {
    for (const sections of Object.values(HELP_CONTENT)) {
      for (const markdown of Object.values(sections)) {
        expect(getHelpSectionTitle(markdown)).toBeTruthy();
      }
    }
  });
});

describe("resolveHelpImage", () => {
  const images = { "/src/content/help/img/sermo.png": "/assets/sermo-abc123.png" };

  it("traduce la ruta relativa al .md a la URL de Vite", () => {
    expect(resolveHelpImage("../img/sermo.png", images)).toBe("/assets/sermo-abc123.png");
  });

  it("no toca lo que no es una imagen del instructivo", () => {
    // Sin `../` la ruta es relativa a la carpeta del idioma y rompe el PDF.
    expect(resolveHelpImage("img/sermo.png", images)).toBeUndefined();
    expect(resolveHelpImage("../img/falta.png", images)).toBeUndefined();
    expect(resolveHelpImage("https://example.com/sermo.png", images)).toBeUndefined();
    expect(resolveHelpImage("../img/../secreto.png", images)).toBeUndefined();
  });
});
