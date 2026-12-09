// Se renderiza a HTML con react-dom/server, como el resto del visor: el
// proyecto no tiene jsdom. El arrastre y el teclado se prueban en
// liveViewport.test.ts (scrollTo, scrollKey).
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import "@/i18n";
import { formatTime } from "@/features/operation-viewer/services/instantValues";
import { FOLLOW_LIVE, type LiveView, type TimeSpan } from "../services/liveViewport";
import { LiveScrollbar } from "./LiveScrollbar";

const S = 1000;
const T0 = Date.UTC(2026, 11, 8, 17, 0, 0);
const FULL: TimeSpan = { start: T0, end: T0 + 300 * S };

function render(view: LiveView, windowMs: number, span: TimeSpan | null = FULL) {
  return renderToStaticMarkup(
    <LiveScrollbar span={span} windowMs={windowMs} view={view} onChange={() => {}} />,
  );
}

const slider = (html: string) => html.match(/<div[^>]*role="slider"[^>]*>/)?.[0] ?? "";

describe("LiveScrollbar", () => {
  it("sin muestras no se muestra", () => {
    expect(render(FOLLOW_LIVE, 60 * S, null)).toBe("");
  });

  it("muestra la hora de lo mas viejo y lo mas nuevo guardado", () => {
    const html = render(FOLLOW_LIVE, 60 * S);
    expect(html).toContain(formatTime(FULL.start));
    expect(html).toContain(formatTime(FULL.end));
  });

  it("siguiendo el vivo, la manija esta contra la derecha y mide la ventana", () => {
    const tag = slider(render(FOLLOW_LIVE, 60 * S));
    expect(tag).toContain("left:80%");
    expect(tag).toContain("width:20%");
    expect(tag).toContain('tabindex="0"');
    expect(tag).toContain(`aria-valuenow="${FULL.end}"`);
  });

  it("detenida, lee el tramo que se ve", () => {
    const end = T0 + 200 * S;
    const tag = slider(render({ follow: false, endAt: end }, 60 * S));
    expect(tag).toContain(`aria-valuenow="${end}"`);
    expect(tag).toContain(`aria-valuetext="de ${formatTime(end - 60 * S)} a ${formatTime(end)}"`);
    expect(tag).toContain('aria-label="Desplazar el gráfico en el tiempo"');
  });

  it("con 5 min (o pocos datos) queda deshabilitada y lo explica", () => {
    const html = render(FOLLOW_LIVE, 300 * S);
    expect(html).toContain('title="No hay más datos guardados que los que se ven."');
    expect(html).toMatch(/class="live-scroll [^"]*is-disabled"/);
    const tag = slider(html);
    expect(tag).toContain('aria-disabled="true"');
    expect(tag).toContain('tabindex="-1"');
    expect(tag).toContain("width:100%");
  });
});

describe("En vivo / volver al vivo (tarea 8.3)", () => {
  const toggle = (html: string) => html.match(/<button[^>]*data-live-toggle[^>]*>.*?<\/button>/)?.[0] ?? "";
  const paused: LiveView = { follow: false, endAt: T0 + 200 * S };

  it("siguiendo el vivo dice En vivo con el punto verde, y no hace nada", () => {
    const tag = toggle(render(FOLLOW_LIVE, 60 * S));
    expect(tag).toContain("En vivo");
    expect(tag).toContain("is-live");
    expect(tag).toContain("bg-good pulse-dot");
    expect(tag).toContain('aria-disabled="true"');
    expect(tag).not.toContain("title=");
  });

  it("detenida sigue en el mismo lugar, con el punto gris, y se puede tocar para volver", () => {
    const tag = toggle(render(paused, 60 * S));
    expect(tag).toContain("En vivo");
    expect(tag).toContain("is-paused");
    expect(tag).toContain("bg-band");
    expect(tag).not.toContain("aria-disabled");
    expect(tag).toContain('title="Volver al vivo"');
    // El lector de pantalla escucha que esta detenida y que hace.
    expect(tag).toContain('<span class="sr-only"> Detenido. Tocar para volver al vivo.</span>');
  });

  it("al volver al vivo (lo que hace el control) la manija vuelve a la derecha", () => {
    const html = render(FOLLOW_LIVE, 60 * S);
    expect(toggle(html)).toContain("is-live");
    expect(slider(html)).toContain(`aria-valuenow="${FULL.end}"`);
  });

  it("sin nada para recorrer la vista sigue el vivo", () => {
    expect(toggle(render(paused, 300 * S))).toContain("is-live");
  });
});
