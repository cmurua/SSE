// Se renderiza a HTML con react-dom/server: el proyecto no tiene jsdom, asi
// que no hay clics. Lo que pasa al elegir un idioma (setLanguage) se prueba en
// src/i18n/index.test.ts y el teclado del menu en languageMenu.test.ts; aca,
// que cada variante muestre el idioma activo y sea accesible.
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it } from "vitest";
import i18n from "@/i18n";
import { LanguageSelector } from "./LanguageSelector";

afterEach(async () => {
  await i18n.changeLanguage("es");
});

/** Atributos y texto de cada <button> del HTML, en orden. */
function buttons(html: string) {
  return [...html.matchAll(/<button ([^>]*)>([\s\S]*?)<\/button>/g)].map(([, attrs, body]) => ({
    attrs,
    attr: (name: string) => new RegExp(`${name}="([^"]*)"`).exec(attrs)?.[1],
    text: body.replace(/<[^>]+>/g, ""),
  }));
}

describe("LanguageSelector, variante menu (encabezado)", () => {
  it("cerrado: un boton con la bandera y el codigo del idioma activo", () => {
    const html = renderToStaticMarkup(<LanguageSelector variant="menu" />);
    const [button] = buttons(html);
    expect(buttons(html)).toHaveLength(1);
    expect(button.attr("aria-haspopup")).toBe("menu");
    expect(button.attr("aria-expanded")).toBe("false");
    expect(button.attr("aria-label")).toBe("Idioma: Español (ES)");
    expect(button.text).toBe("es");
    expect(html).toContain('data-flag="es"');
    expect(html).not.toContain('role="menu"');
  });

  it("abierto: los tres idiomas, con su nombre propio y el activo marcado", () => {
    const html = renderToStaticMarkup(<LanguageSelector variant="menu" defaultOpen />);
    const [toggle, ...items] = buttons(html);
    expect(toggle.attr("aria-expanded")).toBe("true");
    expect(html).toMatch(/<ul id="[^"]+" role="menu" aria-label="Idioma"/);
    expect(toggle.attr("aria-controls")).toBe(/<ul id="([^"]+)"/.exec(html)?.[1]);

    expect(items.map((b) => [b.attr("lang"), b.text])).toEqual([
      ["es", "Español"],
      ["en", "English"],
      ["pt", "Português"],
    ]);
    expect(items.map((b) => b.attr("role"))).toEqual(Array(3).fill("menuitemradio"));
    expect(items.map((b) => b.attr("aria-checked"))).toEqual(["true", "false", "false"]);
    // Solo la opcion activa entra en el orden de tabulacion.
    expect(items.map((b) => b.attr("tabindex"))).toEqual(["0", "-1", "-1"]);
  });

  it("sigue al idioma activo, y los nombres no se traducen", async () => {
    await i18n.changeLanguage("pt");
    const html = renderToStaticMarkup(<LanguageSelector variant="menu" defaultOpen />);
    const [toggle, ...items] = buttons(html);
    expect(toggle.attr("aria-label")).toBe("Idioma: Português (PT)");
    expect(toggle.text).toBe("pt");
    expect(items.map((b) => b.attr("aria-checked"))).toEqual(["false", "false", "true"]);
    expect(items.map((b) => b.text)).toEqual(["Español", "English", "Português"]);

    await i18n.changeLanguage("en");
    const [enToggle] = buttons(renderToStaticMarkup(<LanguageSelector variant="menu" />));
    expect(enToggle.attr("aria-label")).toBe("Language: English (EN)");
  });
});

describe("LanguageSelector, variante flags (login)", () => {
  it("las tres banderas en un grupo con nombre, el activo presionado", () => {
    const html = renderToStaticMarkup(<LanguageSelector variant="flags" />);
    expect(html).toMatch(/role="group" aria-label="Idioma"/);
    const flags = buttons(html);
    expect(flags.map((b) => [b.attr("lang"), b.attr("title"), b.text])).toEqual([
      ["es", "Español", "Español"],
      ["en", "English", "English"],
      ["pt", "Português", "Português"],
    ]);
    expect(flags.map((b) => b.attr("aria-pressed"))).toEqual(["true", "false", "false"]);
    expect(["es", "en", "pt"].every((code) => html.includes(`data-flag="${code}"`))).toBe(true);
  });

  it("la palabra Idioma se muestra solo si se pide, y no se lee dos veces", async () => {
    expect(renderToStaticMarkup(<LanguageSelector variant="flags" />)).not.toMatch(
      /<span aria-hidden="true"[^>]*>Idioma<\/span>/,
    );
    await i18n.changeLanguage("en");
    const html = renderToStaticMarkup(<LanguageSelector variant="flags" showLabel />);
    expect(html).toMatch(/<span aria-hidden="true"[^>]*>Language<\/span>/);
    expect(buttons(html).map((b) => b.attr("aria-pressed"))).toEqual(["false", "true", "false"]);
  });
});
