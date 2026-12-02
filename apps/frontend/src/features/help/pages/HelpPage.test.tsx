// Se renderiza a HTML con react-dom/server, como el resto de las pantallas: el
// proyecto no tiene jsdom. Por eso no hay clics: cambiar de pestana es navegar
// a la ruta de otra seccion, y se prueba renderizando cada ruta y mirando a
// donde apuntan las pestanas. Por la misma razon la redireccion de una seccion
// inexistente no se ve en la URL (<Navigate> navega en un efecto, que en un
// render estatico no corre): se prueba que la pantalla no muestra nada, y el
// destino de la redireccion en resolveHelpRoute (helpRoutes.test.ts).
import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import i18n from "@/i18n";
import { LANGUAGES } from "@/i18n/languages";
import { HelpMarkdown } from "../components/HelpMarkdown";
import { HELP_SECTIONS } from "../services/helpContent";
import { manualPdfUrl } from "../services/helpRoutes";
import { HelpPage } from "./HelpPage";

function renderAt(url: string) {
  return renderToStaticMarkup(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/help" element={<HelpPage />} />
        <Route path="/help/:section" element={<HelpPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

const TAB_LABELS = ["Introducción", "Tiempo real", "Históricos", "Glosario"];

/** Pestanas en orden: href, texto y si es la activa. */
function tabs(html: string) {
  const nav = /<nav [^>]*>([\s\S]*?)<\/nav>/.exec(html)?.[1] ?? "";
  return [...nav.matchAll(/<a ([^>]*)>([^<]*)<\/a>/g)].map(([, attrs, label]) => ({
    href: /href="([^"]*)"/.exec(attrs)?.[1],
    label,
    active: attrs.includes('aria-current="page"'),
  }));
}

/** El titulo (oculto a la vista) de la seccion que muestra el panel. */
const panelTitles = (html: string) =>
  [...html.matchAll(/<h1 class="sr-only">([^<]*)<\/h1>/g)].map(([, title]) => title);

describe("HelpPage", () => {
  it("muestra el titulo de la pantalla", () => {
    expect(renderAt("/help/introduccion")).toContain('<div class="banner">Guía de ayuda</div>');
  });

  it("ofrece el manual en PDF en todas las secciones", () => {
    for (const section of HELP_SECTIONS) {
      const link = /<a [^>]*data-manual-pdf[^>]*>([^<]*)<\/a>/.exec(renderAt(`/help/${section}`));
      expect(link?.[0]).toContain(`href="${manualPdfUrl("es")}"`);
      expect(link?.[0]).toContain("download");
      expect(link?.[1]).toBe("Descargar manual (PDF)");
    }
  });

  it.each(LANGUAGES)("el manual en %s existe y es el que se ofrece en ese idioma", async (lng) => {
    await i18n.changeLanguage(lng);
    const link = /<a [^>]*data-manual-pdf[^>]*>/.exec(renderAt("/help/introduccion"))?.[0] ?? "";
    expect(link).toContain(`href="${manualPdfUrl(lng)}"`);
    expect(manualPdfUrl(lng)).toContain(`-${lng}.pdf`);
    // public/ se sirve en la raiz de la app: /manual/x.pdf es public/manual/x.pdf.
    const file = manualPdfUrl(lng).replace(import.meta.env.BASE_URL, "");
    expect(existsSync(resolve(process.cwd(), "public", file))).toBe(true);
    await i18n.changeLanguage("es");
  });

  it("un idioma que la app no tiene baja el manual en espanol", () => {
    expect(manualPdfUrl("fr")).toBe(manualPdfUrl("es"));
  });

  it("muestra las cuatro pestanas, en orden, con el titulo de su archivo y su ruta", () => {
    expect(tabs(renderAt("/help/introduccion"))).toEqual([
      { href: "/help/introduccion", label: "Introducción", active: true },
      { href: "/help/tiempo-real", label: "Tiempo real", active: false },
      { href: "/help/historicos", label: "Históricos", active: false },
      { href: "/help/glosario", label: "Glosario", active: false },
    ]);
  });

  it("al cambiar de pestana se marca esa pestana y se muestra solo su seccion", () => {
    HELP_SECTIONS.forEach((section, i) => {
      const html = renderAt(`/help/${section}`);
      expect(tabs(html).map((tab) => tab.active)).toEqual(HELP_SECTIONS.map((s) => s === section));
      expect(panelTitles(html)).toEqual([TAB_LABELS[i]]);
      expect(html).toContain(`<section id="${section}" lang="es"`);
    });
  });

  it("la ruta directa a una seccion muestra su contenido", () => {
    const html = renderAt("/help/historicos");
    expect(html).toContain("Criterios de búsqueda");
    expect(html).not.toContain("Cierre de sesión por inactividad");
  });

  it("muestra el glosario en dos columnas, un bloque por termino", () => {
    const html = renderAt("/help/glosario");
    expect(html).toContain('<div class="help-glossary">');
    const terms = [...html.matchAll(/<div class="help-term"><h2>([^<]*)<\/h2><p>/g)].map(
      ([, term]) => term,
    );
    expect(terms).toEqual([
      "SERMO",
      "SCRAM",
      "RA-0",
      "Reactividad",
      "pcm",
      "Período",
      "Barras de control",
      "Moderador",
      "CIC / BF₃",
      "Operación",
      "Muestra",
      "Consigna",
    ]);
  });

  it("las demas secciones no se agrupan como glosario", () => {
    expect(renderAt("/help/introduccion")).not.toContain("help-glossary");
  });

  it("/help y una seccion inexistente no muestran la pantalla (redirigen a la Introduccion)", () => {
    expect(renderAt("/help")).toBe("");
    expect(renderAt("/help/reportes")).toBe("");
  });

  it("no incluye la seccion de reportes ni las notas para quien edita", () => {
    for (const section of HELP_SECTIONS) {
      const html = renderAt(`/help/${section}`);
      expect(html).not.toMatch(/reportar|sugerencias/i);
      expect(html).not.toContain("provisorio");
    }
  });
});

describe("HelpMarkdown", () => {
  it("no renderiza HTML incrustado ni enlaces javascript:", () => {
    const html = renderToStaticMarkup(
      <HelpMarkdown
        markdown={'<b onclick="x()">hola</b>\n\n[link](javascript:alert(1)) [unc](https://www.unc.edu.ar)'}
      />,
    );
    expect(html).not.toContain("<b");
    expect(html).not.toContain("javascript:");
    expect(html).toContain('href="https://www.unc.edu.ar"');
  });

  it("por defecto deja el titulo visible y no agrupa terminos", () => {
    const html = renderToStaticMarkup(<HelpMarkdown markdown={"# Glosario\n\n## A\n\nUno."} />);
    expect(html).toBe('<div class="prose-sse"><h1>Glosario</h1>\n<h2>A</h2>\n<p>Uno.</p></div>');
  });

  it("con glossary agrupa cada `##` con todo lo que le sigue hasta el proximo", () => {
    const html = renderToStaticMarkup(
      <HelpMarkdown
        hideTitle
        glossary
        markdown={"# Glosario\n\n## A\n\nUno.\n\nDos.\n\n## B\n\n- tres"}
      />,
    );
    expect(html.replace(/\n/g, "")).toBe(
      '<div class="prose-sse"><h1 class="sr-only">Glosario</h1>' +
        '<div class="help-glossary">' +
        '<div class="help-term"><h2>A</h2><p>Uno.</p><p>Dos.</p></div>' +
        '<div class="help-term"><h2>B</h2><ul><li>tres</li></ul></div>' +
        "</div></div>",
    );
  });

  it("con glossary y sin terminos deja el texto igual", () => {
    const html = renderToStaticMarkup(<HelpMarkdown glossary markdown={"# Glosario\n\nNada."} />);
    expect(html).toBe('<div class="prose-sse"><h1>Glosario</h1>\n<p>Nada.</p></div>');
  });
});
