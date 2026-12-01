// Se renderiza a HTML con react-dom/server: el proyecto no tiene jsdom.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import "@/i18n";
import {
  RA0_FACTS,
  RA0_HIGHLIGHTS,
  RA0_HISTORY,
  RA0_SERVICES,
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

  it("se lee de arriba hacia abajo: foto y cifras, que es y ficha, historia, que se hace, ubicacion", () => {
    expect(sectionOrder(html)).toEqual([
      "hero",
      "intro",
      "facts",
      "history",
      "mission",
      "work-lines",
      "services",
      "location",
    ]);
  });

  it("abre con la foto de la consola y las cuatro cifras clave, en una sola tarjeta", () => {
    const hero = /data-section="hero"[^>]*>(.*?)<\/section>/.exec(html)?.[1] ?? "";
    expect(hero).toMatch(/<img[^>]*alt="Consola de control del RA-0[^"]*"/);
    expect(hero).toContain("data-highlight");
    const highlights = [...html.matchAll(/data-highlight="([^"]+)"/g)].map(([, id]) => id);
    expect(highlights).toEqual([...RA0_HIGHLIGHTS]);
    expect(text(html)).toContain("Sistemas de parada independientes");
  });

  it("cierra con la ubicacion: el mapa, la direccion y la atribucion de OpenStreetMap", () => {
    const card = /data-section="location"[^>]*>(.*?)<\/section>/.exec(html)?.[1] ?? "";
    expect(card).toMatch(/<img[^>]*alt="Mapa de Ciudad Universitaria[^"]*"/);
    expect(text(card)).toContain("Ubicación");
    expect(text(card)).toContain("Av. Vélez Sarsfield 1600");
    expect(text(card)).toContain("OpenStreetMap");
    expect(card).not.toContain("href=");
  });

  it("no cita fuentes ni muestra operador ni ubicacion", () => {
    expect(html).not.toContain('data-section="sources"');
    expect(html).not.toMatch(/data-fact="(operator|location)"/);
  });

  it("la ficha tiene todos los datos, en orden y con valor: nada queda a confirmar", () => {
    const shown = facts(html);
    expect(shown.map(([id]) => id)).toEqual([...RA0_FACTS]);
    for (const [id, label, value] of shown) {
      expect(label, id).not.toBe("");
      expect(value, id).not.toBe("");
    }
    expect(Object.fromEntries(shown.map(([id, , value]) => [id, value]))).toMatchObject({
      type: "Tanque",
      moderator: "Agua liviana",
      firstCriticality: "1965",
    });
    expect(text(html)).not.toMatch(/a confirmar/i);
  });

  it("la historia es una linea de tiempo con cada hito y su fecha", () => {
    const items = [...html.matchAll(/data-history="([^"]+)"/g)].map(([, id]) => id);
    expect(items).toEqual([...RA0_HISTORY]);
    expect(text(html)).toContain("El 23 de agosto llega a crítico en Córdoba.");
    // Desde 2021 esta fuera de servicio (Resolucion ARN 370/2021).
    expect(items.slice(-2)).toEqual(["outOfService", "today"]);
    expect(text(html)).toContain("no está operando");
  });

  it("muestra la mision con el equipamiento, las lineas de trabajo y los servicios", () => {
    expect(html).toContain('data-section="equipment"');
    expect(listItems(html, "work-lines")).toBe(RA0_WORK_LINES.length);
    expect(listItems(html, "services")).toBe(RA0_SERVICES.length);
  });
});
