import { describe, expect, it } from "vitest";
import { LANGUAGES, LANGUAGE_NAMES, detectLanguage, toLanguage } from "./languages";

describe("toLanguage", () => {
  it("toma el idioma base de una etiqueta con region", () => {
    expect(toLanguage("pt-BR")).toBe("pt");
    expect(toLanguage("en_US")).toBe("en");
    expect(toLanguage("ES-ar")).toBe("es");
  });

  it("devuelve null para idiomas no soportados o vacios", () => {
    expect(toLanguage("fr-FR")).toBeNull();
    expect(toLanguage("")).toBeNull();
    expect(toLanguage(null)).toBeNull();
    expect(toLanguage(undefined)).toBeNull();
  });
});

describe("detectLanguage", () => {
  it("la preferencia guardada gana sobre el navegador", () => {
    expect(detectLanguage({ stored: "pt", browser: ["en-US", "es-AR"] })).toBe("pt");
  });

  it("sin preferencia usa el primer idioma soportado del navegador", () => {
    expect(detectLanguage({ stored: null, browser: ["fr-FR", "en-GB", "es"] })).toBe("en");
  });

  it("ignora una preferencia guardada invalida", () => {
    expect(detectLanguage({ stored: "klingon", browser: ["pt-PT"] })).toBe("pt");
  });

  it("si nada sirve, espanol", () => {
    expect(detectLanguage({ stored: null, browser: [] })).toBe("es");
    expect(detectLanguage({ stored: null, browser: ["de-DE", "fr"] })).toBe("es");
  });
});

describe("LANGUAGE_NAMES", () => {
  it("cada idioma tiene su nombre, escrito en ese idioma", () => {
    expect(Object.keys(LANGUAGE_NAMES).sort()).toEqual([...LANGUAGES].sort());
    expect(LANGUAGE_NAMES).toEqual({ es: "Español", en: "English", pt: "Português" });
  });
});
