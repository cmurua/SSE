import { describe, expect, it } from "vitest";
import { HELP_SECTIONS } from "./helpContent";
import { HELP_DEFAULT_SECTION, helpPath, parseHelpSection, resolveHelpRoute } from "./helpRoutes";

describe("helpRoutes", () => {
  it("cada seccion tiene su ruta /help/<id>", () => {
    expect(HELP_SECTIONS.map(helpPath)).toEqual([
      "/help/introduccion",
      "/help/tiempo-real",
      "/help/historicos",
      "/help/glosario",
    ]);
  });

  it("la seccion por defecto es la Introduccion", () => {
    expect(HELP_DEFAULT_SECTION).toBe("introduccion");
  });

  it("acepta solo ids de seccion conocidos", () => {
    for (const section of HELP_SECTIONS) expect(parseHelpSection(section)).toBe(section);
    // La pestana de reportes del prototipo no se porta (tarea 6.1).
    for (const param of [undefined, "", "reportes", "report", "Glosario", "glosario/"]) {
      expect(parseHelpSection(param)).toBeUndefined();
    }
  });

  it("una seccion conocida se muestra, sin redirigir", () => {
    for (const section of HELP_SECTIONS) expect(resolveHelpRoute(section)).toEqual({ section });
  });

  it("/help sin seccion y una seccion inexistente redirigen a la Introduccion", () => {
    for (const param of [undefined, "reportes", "Glosario"]) {
      expect(resolveHelpRoute(param)).toEqual({ redirectTo: "/help/introduccion" });
    }
  });
});
