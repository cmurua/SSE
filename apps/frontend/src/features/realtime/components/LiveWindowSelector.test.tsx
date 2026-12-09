// Se renderiza a HTML con react-dom/server, como el resto del visor: el
// proyecto no tiene jsdom.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import "@/i18n";
import { LiveWindowSelector } from "./LiveWindowSelector";

const noop = () => {};

/** Los <button> de las opciones, en orden. */
function buttons(html: string): string[] {
  return html.match(/<button[^>]*data-window="\d+"[^>]*>.*?<\/button>/g) ?? [];
}

const label = (tag: string) => tag.replace(/<[^>]+>/g, "");
const isPressed = (tag: string) => /aria-pressed="true"/.test(tag);

describe("LiveWindowSelector", () => {
  it("muestra las cinco ventanas en orden", () => {
    const html = renderToStaticMarkup(<LiveWindowSelector windowMs={300_000} onChange={noop} />);
    expect(buttons(html).map(label)).toEqual(["10 s", "30 s", "1 min", "2 min", "5 min"]);
  });

  it("marca solo la ventana elegida", () => {
    const html = renderToStaticMarkup(<LiveWindowSelector windowMs={30_000} onChange={noop} />);
    expect(buttons(html).map(isPressed)).toEqual([false, true, false, false, false]);
  });

  it("es un grupo con nombre accesible", () => {
    const html = renderToStaticMarkup(<LiveWindowSelector windowMs={300_000} onChange={noop} />);
    expect(html).toContain('role="group" aria-label="Tiempo que muestra el gráfico"');
  });
});
