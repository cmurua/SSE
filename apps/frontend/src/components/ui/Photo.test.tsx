// Se renderiza a HTML con react-dom/server: el proyecto no tiene jsdom.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { Photo } from "./Photo";

describe("Photo", () => {
  it("muestra la foto con su texto alternativo y el epigrafe", () => {
    const html = renderToStaticMarkup(
      <Photo src="/sala.webp" alt="Sala de control" caption="Sala · RA-0" />,
    );
    expect(html).toMatch(/<img[^>]*src="\/sala.webp"[^>]*alt="Sala de control"/);
    expect(html).toContain("<figcaption");
    expect(html).toContain("Sala · RA-0");
  });

  it("sin epigrafe no deja un figcaption vacio", () => {
    expect(renderToStaticMarkup(<Photo src="/sala.webp" alt="Sala" />)).not.toContain("figcaption");
  });
});
