// Se renderiza a HTML con react-dom/server: el proyecto no tiene jsdom.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import "@/i18n";
import { Photo } from "./Photo";

describe("Photo", () => {
  it("con src muestra la foto con su texto alternativo", () => {
    const html = renderToStaticMarkup(
      <Photo src="/sala.jpg" alt="Sala de control" caption="Sala · RA-0" />,
    );
    expect(html).toContain('data-photo="ready"');
    expect(html).toMatch(/<img[^>]*src="\/sala.jpg"[^>]*alt="Sala de control"/);
    expect(html).toContain("Sala · RA-0");
  });

  it("sin src deja el recuadro con el aviso de foto pendiente", () => {
    const html = renderToStaticMarkup(<Photo src={null} alt="Sala de control" />);
    expect(html).toContain('data-photo="pending"');
    expect(html).not.toContain("<img");
    expect(html).toContain("Foto pendiente de autorización");
  });
});
