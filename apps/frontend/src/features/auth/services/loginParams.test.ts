import { describe, expect, it } from "vitest";
import { LOGIN_ERRORS, safeReturnPath, toLoginError, toLoginReason } from "./loginParams";

describe("safeReturnPath", () => {
  it.each([
    "/",
    "/realtime",
    "/historicals/OP-1?page=2",
    "/help/glosario#reactividad",
    "/apis",
    "/x/api",
    // Codificado dos veces: decodificado una vez es "%2e%2e", no "..".
    "/x/%252e%252e/api",
  ])("acepta la ruta del SPA %j", (to) => {
    expect(safeReturnPath(to)).toBe(to);
  });

  // Los mismos casos que tests/domains/auth/test_router.py del backend.
  it.each([
    "//sitio.com",
    "https://sitio.com",
    "/\\sitio.com",
    "realtime",
    "",
    "/api/v1/auth/me",
    "/api",
    "/api?x=1",
    "/x/../api/v1/auth/me",
    "/x/%2e%2e/api/v1/auth/me",
    "/x/%2E%2E/api/v1/auth/me",
    "/%61pi/v1/auth/me",
    "/./realtime",
    "/realtime\r\nSet-Cookie: x=1",
    "/realtime\u007f",
    "/realtime%",
  ])("cambia %j por /", (to) => {
    expect(safeReturnPath(to)).toBe("/");
  });

  it("sin `to` vuelve a /", () => {
    expect(safeReturnPath(null)).toBe("/");
    expect(safeReturnPath(undefined)).toBe("/");
  });
});

describe("toLoginError", () => {
  it.each(LOGIN_ERRORS)("reconoce %s", (error) => {
    expect(toLoginError(error)).toBe(error);
  });

  it.each([null, undefined, "", "otro", "CAS_REJECTED", "toString"])("ignora %j", (value) => {
    expect(toLoginError(value)).toBeNull();
  });
});

describe("toLoginReason", () => {
  it("reconoce el cierre por inactividad", () => {
    expect(toLoginReason("idle")).toBe("idle");
  });

  it.each([null, undefined, "", "otro", "IDLE", "toString"])("ignora %j", (value) => {
    expect(toLoginReason(value)).toBeNull();
  });
});
