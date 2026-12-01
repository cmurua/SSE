import { describe, expect, it } from "vitest";
import i18n from "@/i18n";
import { documentTitle } from "./documentTitle";

const tIn = (lng: string) => (key: string) => i18n.t(key, { lng, ns: "common" });

describe("documentTitle", () => {
  it("nombra la pantalla y el sistema", () => {
    const t = tIn("es");
    expect(documentTitle("/realtime", t)).toBe("Tiempo Real · SSE");
    expect(documentTitle("/historicals", t)).toBe("Históricos · SSE");
    expect(documentTitle("/about", t)).toBe("Conozca el RA-0 · SSE");
  });

  it("el detalle y las secciones de la Ayuda toman el de su pantalla", () => {
    const t = tIn("es");
    expect(documentTitle("/historicals/OP-2026-010", t)).toBe("Históricos · SSE");
    expect(documentTitle("/help/glosario", t)).toBe("Ayuda · SSE");
  });

  it("Inicio y las demas rutas llevan el nombre completo", () => {
    const t = tIn("es");
    expect(documentTitle("/", t)).toBe("SSE — Sistema de Soporte a la Enseñanza · RA-0");
    expect(documentTitle("/login", t)).toBe(documentTitle("/", t));
  });

  it("sigue al idioma", () => {
    expect(documentTitle("/historicals", tIn("en"))).toBe("History · SSE");
    expect(documentTitle("/about", tIn("pt"))).toBe("Conheça o RA-0 · SSE");
  });
});
