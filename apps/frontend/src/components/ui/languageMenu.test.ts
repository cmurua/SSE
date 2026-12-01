import { describe, expect, it } from "vitest";
import { MENU_OPEN_KEYS, menuKeyTarget } from "./languageMenu";

describe("menuKeyTarget", () => {
  it("las flechas recorren las opciones en ciclo", () => {
    expect(menuKeyTarget("ArrowDown", 0, 3)).toBe(1);
    expect(menuKeyTarget("ArrowDown", 2, 3)).toBe(0);
    expect(menuKeyTarget("ArrowUp", 1, 3)).toBe(0);
    expect(menuKeyTarget("ArrowUp", 0, 3)).toBe(2);
  });

  it("Inicio y Fin van a la primera y a la ultima", () => {
    expect(menuKeyTarget("Home", 2, 3)).toBe(0);
    expect(menuKeyTarget("End", 0, 3)).toBe(2);
  });

  it("las demas teclas no mueven el foco", () => {
    for (const key of ["Enter", " ", "Escape", "Tab", "a"]) {
      expect(menuKeyTarget(key, 1, 3)).toBeNull();
    }
    expect(menuKeyTarget("ArrowDown", 0, 0)).toBeNull();
  });

  it("el boton abre el menu con las flechas", () => {
    expect(MENU_OPEN_KEYS).toEqual(["ArrowDown", "ArrowUp"]);
  });
});
