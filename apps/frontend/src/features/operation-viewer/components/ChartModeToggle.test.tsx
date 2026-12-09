// Se renderiza a HTML con react-dom/server, como el resto del visor: el
// proyecto no tiene jsdom.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import "@/i18n";
import { ChartModeGroup, ChartModeToggle } from "./ChartModeToggle";

const noop = () => {};
const HINT = "Elija 2 variables para ver una en función de la otra.";

/** El <span> del aviso del X·Y, o null si no esta. */
const hintSpan = (html: string) => html.match(/<span id="[^"]+" class="([^"]*)">([^<]*)<\/span>/);

describe("ChartModeToggle", () => {
  it("con 2 variables no hay aviso ni tooltip", () => {
    const html = renderToStaticMarkup(<ChartModeToggle mode="time" xyAvailable onChange={noop} />);
    expect(html).not.toContain(HINT);
  });

  it("con menos de 2, el X·Y queda deshabilitado con el aviso al lado y como tooltip", () => {
    const html = renderToStaticMarkup(<ChartModeToggle mode="time" xyAvailable={false} onChange={noop} />);
    expect(html).toMatch(/<button[^>]*disabled=""[^>]*data-mode="xy"/);
    expect(hintSpan(html)?.[1]).toBe("text-[11px] text-muted");
    expect(hintSpan(html)?.[2]).toBe(HINT);
    expect(html).toContain(`title="${HINT}"><button`);
  });

  it("sin aviso al lado (Tiempo Real) queda solo para lectores de pantalla y como tooltip", () => {
    const html = renderToStaticMarkup(
      <ChartModeToggle mode="time" xyAvailable={false} onChange={noop} inlineHint={false} />,
    );
    expect(hintSpan(html)?.[1]).toBe("sr-only");
    expect(html).toContain(`title="${HINT}"><button`);
    // El boton deshabilitado lo anuncia.
    const id = html.match(/<span id="([^"]+)"/)?.[1];
    expect(html).toContain(`aria-describedby="${id}"`);
  });
});

describe("ChartModeGroup", () => {
  it("con stretch, en pantallas chicas ocupa todo el ancho con los botones parejos", () => {
    const html = renderToStaticMarkup(
      <ChartModeGroup mode="time" xyAvailable onChange={noop} stretch />,
    );
    expect(html).toContain('class="flex items-center gap-1 bg-app rounded-full p-1 w-full sm:w-auto"');
    expect(html.match(/class="flex flex-1 sm:flex-none"/g)).toHaveLength(2);
    // Sin tarjeta propia: la pone la pagina.
    expect(html).not.toContain("card");
  });
});
