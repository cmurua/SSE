// Se renderiza a HTML con react-dom/server: el proyecto no tiene jsdom.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import "@/i18n";
import {
  RA0_FACTS,
  RA0_HIGHLIGHTS,
  RA0_HISTORY,
  RA0_SERVICES,
  RA0_SOURCES,
  RA0_WORK_LINES,
} from "../content/ra0";
import { AboutPage } from "./AboutPage";

const text = (html: string) => html.replace(/<[^>]+>/g, "");

/** Etiqueta y valor de cada dato de la ficha (data-fact="id"), en orden. */
function facts(html: string): [string, string, string][] {
  return [...html.matchAll(/data-fact="([^"]+)"[^>]*>(.*?)<\/div>/g)].map(([, id, body]) => [
    id,
    /<dt[^>]*>(.*?)<\/dt>/.exec(body)?.[1] ?? "",
    /<dd[^>]*>(.*?)<\/dd>/.exec(body)?.[1] ?? "",
  ]);
}

/** Cantidad de <li> dentro de la seccion data-section="id". */
function listItems(html: string, section: string): number {
  const body = new RegExp(`data-section="${section}"[^>]*>(.*?)</section>`).exec(html)?.[1] ?? "";
  return body.match(/<li[ >]/g)?.length ?? 0;
}

/** Orden en que aparecen las secciones. */
const sectionOrder = (html: string) =>
  [...html.matchAll(/<section[^>]*data-section="([^"]+)"/g)].map(([, id]) => id);

describe("AboutPage", () => {
  const html = renderToStaticMarkup(<AboutPage />);

  it("se lee de arriba hacia abajo: foto y cifras, que es y ficha, historia, que se hace, fuentes", () => {
    expect(sectionOrder(html)).toEqual([
      "hero",
      "intro",
      "facts",
      "history",
      "mission",
      "work-lines",
      "services",
      "sources",
    ]);
  });

  it("abre con la foto de la consola y las cuatro cifras clave", () => {
    expect(html).toMatch(/<img[^>]*alt="Consola de control del RA-0[^"]*"/);
    const highlights = [...html.matchAll(/data-highlight="([^"]+)"/g)].map(([, id]) => id);
    expect(highlights).toEqual([...RA0_HIGHLIGHTS]);
    expect(text(html)).toContain("1 W");
  });

  it("la ficha tiene todos los datos, en orden y con valor: nada queda a confirmar", () => {
    const shown = facts(html);
    expect(shown.map(([id]) => id)).toEqual([...RA0_FACTS]);
    for (const [id, label, value] of shown) {
      expect(label, id).not.toBe("");
      expect(value, id).not.toBe("");
    }
    expect(Object.fromEntries(shown.map(([id, , value]) => [id, value]))).toMatchObject({
      moderator: "Agua liviana desmineralizada",
      firstCriticality: "1965",
      operator: "Universidad Nacional de Córdoba",
    });
    expect(text(html)).not.toMatch(/a confirmar/i);
  });

  it("la historia es una linea de tiempo con cada hito y su fecha", () => {
    const items = [...html.matchAll(/data-history="([^"]+)"/g)].map(([, id]) => id);
    expect(items).toEqual([...RA0_HISTORY]);
    expect(text(html)).toContain("El 23 de agosto llega a crítico en Córdoba.");
  });

  it("muestra la mision con el equipamiento, las lineas de trabajo y los servicios", () => {
    expect(html).toContain('data-section="equipment"');
    expect(listItems(html, "work-lines")).toBe(RA0_WORK_LINES.length);
    expect(listItems(html, "services")).toBe(RA0_SERVICES.length);
  });

  it("cita las fuentes, con enlace a las que son publicas", () => {
    expect(listItems(html, "sources")).toBe(RA0_SOURCES.length);
    for (const source of RA0_SOURCES.filter((s) => s.url)) {
      expect(html).toContain(`href="${source.url}"`);
    }
  });
});
