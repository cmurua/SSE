// Se renderiza a HTML con react-dom/server, como el resto de las pantallas: el
// proyecto no tiene jsdom.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import "@/i18n";
import { HelpMarkdown } from "../components/HelpMarkdown";
import { HelpPage } from "./HelpPage";

describe("HelpPage", () => {
  const html = renderToStaticMarkup(<HelpPage />);

  it("muestra el titulo de la pantalla", () => {
    expect(html).toContain('<div class="banner">Guia de ayuda</div>');
  });

  it("muestra las cuatro secciones, en orden, con su titulo", () => {
    const titles = [...html.matchAll(/<h1>([^<]*)<\/h1>/g)].map(([, title]) => title);
    expect(titles).toEqual(["Introducción", "Tiempo real", "Históricos", "Glosario"]);
    for (const id of ["introduccion", "tiempo-real", "historicos", "glosario"]) {
      expect(html).toContain(`id="${id}"`);
    }
  });

  it("no incluye la seccion de reportes ni las notas para quien edita", () => {
    expect(html).not.toMatch(/reportar|sugerencias/i);
    expect(html).not.toContain("provisorio");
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
});
