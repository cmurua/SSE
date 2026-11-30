// Se renderiza a HTML con react-dom/server: el proyecto no tiene jsdom.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import "@/i18n";
import { RA0_FACTS, RA0_SERVICES, RA0_SOURCES, RA0_WORK_LINES } from "../content/ra0";
import { AboutPage } from "./AboutPage";

const text = (html: string) => html.replace(/<[^>]+>/g, "");

/** Etiqueta y valor de cada dato de la ficha (data-fact="id"). */
function facts(html: string): Record<string, { label: string; value: string; pending: boolean }> {
  const out: Record<string, { label: string; value: string; pending: boolean }> = {};
  for (const [, id, body] of html.matchAll(/data-fact="([^"]+)"[^>]*>(.*?)<\/div>/g)) {
    const dt = /<dt[^>]*>(.*?)<\/dt>/.exec(body)?.[1] ?? "";
    const dd = /<dd([^>]*)>(.*?)<\/dd>/.exec(body);
    out[id] = { label: dt, value: dd?.[2] ?? "", pending: dd?.[1].includes("data-pending") ?? false };
  }
  return out;
}

/** Cantidad de <li> dentro de la seccion data-section="id". */
function listItems(html: string, section: string): number {
  const body = new RegExp(`data-section="${section}"[^>]*>(.*?)</section>`).exec(html)?.[1] ?? "";
  return body.match(/<li[ >]/g)?.length ?? 0;
}

describe("AboutPage", () => {
  const html = renderToStaticMarkup(<AboutPage />);

  it("lista todos los datos de la ficha, en orden", () => {
    expect(Object.keys(facts(html))).toEqual(RA0_FACTS.map((fact) => fact.id));
  });

  it("los datos sin confirmar se ven como pendientes, nunca con un valor", () => {
    const shown = facts(html);
    for (const fact of RA0_FACTS) {
      if (fact.confirmed) {
        expect(shown[fact.id].pending).toBe(false);
        expect(shown[fact.id].value).not.toBe("A confirmar");
      } else {
        expect(shown[fact.id]).toMatchObject({ pending: true, value: "A confirmar" });
      }
    }
    expect(shown.operator.value).toBe("Universidad Nacional de Córdoba");
    expect(shown.moderator.value).toBe("Agua liviana desmineralizada");
  });

  it("el aviso de pendientes aparece solo si queda alguno", () => {
    const note = "Los datos «A confirmar» se publicarán cuando los confirme el personal del RA-0.";
    expect(text(html).includes(note)).toBe(RA0_FACTS.some((fact) => !fact.confirmed));
  });

  it("muestra la mision, las lineas de trabajo, los servicios y el equipamiento", () => {
    expect(html).toContain('data-section="mission"');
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

  it("deja el lugar de la foto con el aviso de pendiente", () => {
    expect(html).toContain('data-photo="pending"');
  });
});
