// La sesion es una cookie del backend: lo que se prueba es que cada request
// la deja viajar (credentials) con el header CSRF, y que un 418 avisa que se
// cerro la sesion.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { API_BASE_URL, ApiError, httpClient } from "./httpClient";
import { ENDPOINTS } from "./endpoints";
import { notifySessionExpired } from "./session";

vi.mock("./session", () => ({ notifySessionExpired: vi.fn() }));

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

// Tipar el mock hace que `fetchMock.mock.calls` sea una tupla y no `any[]`:
// sin esto las aserciones sobre la URL y los headers no compilan con `tsc -b`.
const fetchMock = vi.fn<(url: string, init: RequestInit) => Promise<Response>>();

function initOf(index: number): RequestInit {
  return fetchMock.mock.calls[index][1];
}

function headersOf(index: number): Record<string, string> {
  return initOf(index).headers as Record<string, string>;
}

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockReset();
  vi.mocked(notifySessionExpired).mockReset();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("httpClient", () => {
  it("manda la cookie y el header X-Client-Ajax, sin Authorization", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ ok: true }));

    await httpClient.get("/reactor-state");

    expect(initOf(0).credentials).toBe("same-origin");
    expect(headersOf(0)["X-Client-Ajax"]).toBe("1");
    expect(headersOf(0)).not.toHaveProperty("Authorization");
  });

  it("un POST tambien lleva X-Client-Ajax, y el cuerpo en JSON", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ ok: true }));

    await httpClient.post(ENDPOINTS.exportsLog, { format: "csv" });

    expect(initOf(0).method).toBe("POST");
    expect(headersOf(0)).toMatchObject({
      "X-Client-Ajax": "1",
      "Content-Type": "application/json",
    });
    expect(JSON.parse(initOf(0).body as string)).toEqual({ format: "csv" });
  });

  it("arma la query string salteando los filtros vacios", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse([]));

    await httpClient.get(ENDPOINTS.historicals.operations, {
      params: { from: "2026-01-01", to: undefined, operationId: "" },
    });

    expect(fetchMock.mock.calls[0][0]).toBe(
      `${API_BASE_URL}${ENDPOINTS.historicals.operations}?from=2026-01-01`,
    );
  });

  it("un 418 avisa que se cerro la sesion y rechaza con ApiError", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "Sesión inexistente o vencida" }, 418));

    const result = httpClient.get("/reactor-state");

    await expect(result).rejects.toBeInstanceOf(ApiError);
    await expect(result).rejects.toMatchObject({ status: 418 });
    expect(notifySessionExpired).toHaveBeenCalledOnce();
    // Sin reintentos: no hay nada que renovar.
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it("un 418 sin cuerpo JSON tambien avisa", async () => {
    fetchMock.mockResolvedValueOnce(new Response("I'm a teapot", { status: 418 }));

    await expect(httpClient.get("/reactor-state")).rejects.toMatchObject({
      status: 418,
      body: "I'm a teapot",
    });
    expect(notifySessionExpired).toHaveBeenCalledOnce();
  });

  it("un error de red se propaga sin avisar nada de la sesion", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));

    await expect(httpClient.get("/reactor-state")).rejects.toBeInstanceOf(TypeError);
    expect(notifySessionExpired).not.toHaveBeenCalled();
  });

  it("propaga los demas errores sin tocar la sesion", async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ detail: "no existe" }, 404))
      .mockResolvedValueOnce(jsonResponse({ detail: "Falta el header X-Client-Ajax" }, 403))
      .mockResolvedValueOnce(new Response("Internal Server Error", { status: 500 }));

    await expect(httpClient.get("/historicals/operations/OP-9999")).rejects.toMatchObject({
      status: 404,
      body: { detail: "no existe" },
    });
    await expect(httpClient.post(ENDPOINTS.exportsLog, {})).rejects.toMatchObject({
      status: 403,
    });
    await expect(httpClient.get("/reactor-state")).rejects.toMatchObject({
      status: 500,
      body: "Internal Server Error",
    });
    expect(notifySessionExpired).not.toHaveBeenCalled();
  });
});

describe("httpClient.getBlob (descarga de archivos)", () => {
  function csvResponse(text: string): Response {
    return new Response(text, { status: 200, headers: { "content-type": "text/csv; charset=utf-8" } });
  }

  it("devuelve el archivo como Blob, con la cookie y los parametros", async () => {
    fetchMock.mockResolvedValueOnce(csvResponse("timestamp;POTM4 [W]\r\n"));

    const blob = await httpClient.getBlob("/historicals/operations/OP-1/samples.csv", {
      params: { variables: "POTM4", start: 0 },
    });

    expect(await blob.text()).toBe("timestamp;POTM4 [W]\r\n");
    expect(blob.type).toMatch(/^text\/csv/);
    expect(fetchMock.mock.calls[0][0]).toBe(
      `${API_BASE_URL}/historicals/operations/OP-1/samples.csv?variables=POTM4&start=0`,
    );
    expect(initOf(0).credentials).toBe("same-origin");
    expect(headersOf(0)["X-Client-Ajax"]).toBe("1");
  });

  it("un 418 avisa que se cerro la sesion, igual que get", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "Sesión inexistente o vencida" }, 418));

    await expect(
      httpClient.getBlob("/historicals/operations/OP-1/samples.csv"),
    ).rejects.toMatchObject({ status: 418 });
    expect(notifySessionExpired).toHaveBeenCalledOnce();
  });

  it("un error trae el status y el cuerpo parseado", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "Operacion no encontrada" }, 404));

    await expect(
      httpClient.getBlob("/historicals/operations/OP-9/samples.csv"),
    ).rejects.toMatchObject({ status: 404, body: { detail: "Operacion no encontrada" } });
  });
});
