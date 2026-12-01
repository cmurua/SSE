import { describe, expect, it } from "vitest";
import type { ReactorVariable } from "@/types/reactor";
import { groupVariables } from "@/features/operation-viewer/services/variableSelection";
import { LANGUAGES } from "./languages";
import { RESOURCES } from "./resources";
import { localizeCatalog, localizeVariable } from "./variableNames";

const variable = (id: string, name: string, group: string, group_name: string): ReactorVariable => ({
  id,
  name,
  unit: "W",
  group,
  group_name,
  min: 0,
  max: 10,
  nominal: 5,
  kind: "medida",
});

// Como llega del backend: en espanol.
const POTM4 = variable("POTM4", "Potencia", "SSO", "Supervisión de Operación");
const POSBC1 = variable("POSBC1", "Posición Barra de Control 1", "SBC", "Barras de Control");

describe("localizeVariable", () => {
  it("traduce el nombre y el grupo por id, y deja la unidad", () => {
    expect(localizeVariable(POTM4, "en")).toMatchObject({
      name: "Power",
      group_name: "Operation Supervision",
      unit: "W",
      id: "POTM4",
    });
    expect(localizeVariable(POSBC1, "pt")).toMatchObject({
      name: "Posição Barra de Controle 1",
      group_name: "Barras de Controle",
    });
  });

  it("en espanol usa el nombre con tildes del archivo, no el del backend", () => {
    const sinTildes = variable("TN1", "Temperatura del Nucleo 1", "SCM", "Circuito de Moderador");
    expect(localizeVariable(sinTildes, "es").name).toBe("Temperatura del Núcleo 1");
  });

  it("una senal sin traduccion conserva el nombre del backend", () => {
    const nueva = variable("XYZ9", "Senal Nueva", "SZZ", "Grupo Nuevo");
    expect(localizeVariable(nueva, "en")).toMatchObject({ name: "Senal Nueva", group_name: "Grupo Nuevo" });
  });

  it("guarda el nombre en espanol para poder buscarlo", () => {
    expect(localizeVariable(POTM4, "en").search_terms).toContain("Potencia");
  });
});

describe("busqueda con el catalogo traducido", () => {
  const catalog = localizeCatalog([POTM4, POSBC1], "en");
  const found = (query: string) => groupVariables(catalog, query).flatMap((g) => g.variables.map((v) => v.id));

  it("encuentra por el nombre traducido, por el nombre en espanol y por el id", () => {
    expect(found("power")).toEqual(["POTM4"]);
    expect(found("potencia")).toEqual(["POTM4"]);
    expect(found("posbc1")).toEqual(["POSBC1"]);
  });

  it("sin importar tildes ni mayusculas", () => {
    expect(found("POSICION BARRA")).toEqual(["POSBC1"]);
  });
});

describe("variables.json", () => {
  it.each(LANGUAGES)("%s tiene las 34 senales y los 10 grupos del catalogo", (language) => {
    const file = RESOURCES[language]?.variables as {
      variables: Record<string, string>;
      groups: Record<string, string>;
    };
    expect(Object.keys(file.variables)).toHaveLength(34);
    expect(Object.keys(file.groups)).toHaveLength(10);
  });
});
