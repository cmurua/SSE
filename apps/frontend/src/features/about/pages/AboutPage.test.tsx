// Se renderiza a HTML con react-dom/server: el proyecto no tiene jsdom.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import "@/i18n";
import { RA0_FACTS, RA0_TEACHING_LINES } from "../content/ra0";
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

describe("AboutPage", () => {
  const html = renderToStaticMarkup(<AboutPage />);

  it("lista todos los datos de la ficha, en orden", () => {
    expect(Object.keys(facts(html))).toEqual(RA0_FACTS.map((fact) => fact.id));
  });

  it("los datos sin validar se ven como pendientes, nunca con un valor", () => {
    const shown = facts(html);
    for (const fact of RA0_FACTS) {
      if (fact.validated) {
        expect(shown[fact.id].pending).toBe(false);
        expect(shown[fact.id].value).not.toBe("A confirmar");
      } else {
        expect(shown[fact.id]).toMatchObject({ pending: true, value: "A confirmar" });
      }
    }
    expect(shown.operator.value).toBe("Universidad Nacional de Córdoba");
  });

  it("avisa que la ficha y las lineas didacticas esperan validacion", () => {
    expect(text(html)).toContain(
      "Los datos técnicos se publicarán cuando los valide el personal del RA-0.",
    );
    if (RA0_TEACHING_LINES.length === 0) {
      expect(text(html)).toContain("Se publicarán cuando las valide el personal del RA-0.");
    }
  });

  it("deja el lugar de la foto con el aviso de pendiente", () => {
    expect(html).toContain('data-photo="pending"');
  });
});
