import { describe, expect, it } from "vitest";
import { formatDate, formatNumber, formatTimeOfDay, intlLocale } from "./format";

const CORDOBA = "America/Argentina/Cordoba";
// 9 de abril de 2026, 22:30 en Cordoba (UTC-3).
const DATE = new Date("2026-04-10T01:30:00Z");

describe("intlLocale", () => {
  it("cada idioma usa su variante regional", () => {
    expect(intlLocale("es")).toBe("es-AR");
    expect(intlLocale("en")).toBe("en-US");
    expect(intlLocale("pt")).toBe("pt-BR");
  });

  it("acepta el idioma con region y cae en espanol si no lo conoce", () => {
    expect(intlLocale("pt-PT")).toBe("pt-BR");
    expect(intlLocale("fr")).toBe("es-AR");
  });
});

describe("formatNumber", () => {
  it("usa los separadores de cada idioma", () => {
    expect(formatNumber(7500.5, "es")).toBe("7.500,5");
    expect(formatNumber(7500.5, "en")).toBe("7,500.5");
    expect(formatNumber(7500.5, "pt")).toBe("7.500,5");
  });

  it("respeta las opciones de Intl", () => {
    expect(formatNumber(2.567, "es", { maximumFractionDigits: 1 })).toBe("2,6");
    expect(formatNumber(2.567, "en", { maximumFractionDigits: 1 })).toBe("2.6");
  });
});

describe("formatDate", () => {
  it("dia, mes y anio en el orden de cada idioma", () => {
    expect(formatDate(DATE, "es", CORDOBA)).toBe("09/04/2026");
    expect(formatDate(DATE, "pt", CORDOBA)).toBe("09/04/2026");
    expect(formatDate(DATE, "en", CORDOBA)).toBe("04/09/2026");
  });

  it("una fecha invalida se muestra como raya", () => {
    expect(formatDate(new Date("no es una fecha"), "es")).toBe("—");
  });
});

describe("formatTimeOfDay", () => {
  it("24 h en todos los idiomas", () => {
    for (const language of ["es", "en", "pt"]) {
      expect(formatTimeOfDay(DATE, language, CORDOBA)).toBe("22:30");
    }
  });
});
