import { describe, expect, it } from "vitest";
import i18n from "@/i18n";
import { takeMissingKeys } from "./missingKeys";

describe("control de claves faltantes", () => {
  it("registra una clave que no existe, con su namespace", () => {
    i18n.t("no.existe");
    i18n.t("historicals:viewer.mode.time");
    expect(takeMissingKeys()).toEqual(["common:no.existe", "historicals:viewer.mode.time"]);
  });

  it("no registra las claves que existen, en cualquier idioma", () => {
    i18n.t("common:viewer.mode.time");
    i18n.t("realtime:title", { lng: "pt" });
    expect(takeMissingKeys()).toEqual([]);
  });
});
