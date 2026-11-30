// Los tests corren en Node, sin window ni document: se simulan los dos para
// ver que el cambio de idioma actualiza <html lang> y guarda la preferencia.
import { afterEach, describe, expect, it, vi } from "vitest";
import i18n, { setLanguage } from ".";
import { LANGUAGE_STORAGE_KEY } from "./languages";

afterEach(async () => {
  await i18n.changeLanguage("es");
  vi.unstubAllGlobals();
});

describe("i18n", () => {
  it("sin navegador arranca en espanol", () => {
    expect(i18n.language).toBe("es");
  });

  it("setLanguage cambia el idioma, actualiza <html lang> y guarda la eleccion", async () => {
    const storage = new Map<string, string>();
    const documentElement = { lang: "es" };
    vi.stubGlobal("document", { documentElement });
    vi.stubGlobal("window", {
      localStorage: { setItem: (key: string, value: string) => storage.set(key, value) },
    });

    await setLanguage("pt");

    expect(i18n.language).toBe("pt");
    expect(i18n.t("nav.home")).toBe("Início");
    expect(documentElement.lang).toBe("pt");
    expect(storage.get(LANGUAGE_STORAGE_KEY)).toBe("pt");
  });

  it("si localStorage falla, el idioma cambia igual", async () => {
    vi.stubGlobal("window", {
      localStorage: {
        setItem: () => {
          throw new Error("QuotaExceededError");
        },
      },
    });

    await setLanguage("en");

    expect(i18n.language).toBe("en");
  });
});
