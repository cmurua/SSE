// Se renderiza a HTML con react-dom/server, como el resto de las pantallas:
// el proyecto no tiene jsdom. Las respuestas de la API se cargan de antemano
// en la cache de TanStack Query con las mismas keys que usa la pagina, asi
// que no hay red.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";
import "@/i18n";
import { VARIABLE_CATALOG_KEY } from "@/hooks/useVariableCatalog";
import { reactorStateStore } from "@/store/reactorStateStore";
import type { OperationPage } from "@/types/operation";
import type { ReactorState, ReactorVariable } from "@/types/reactor";
import { OPERATIONS_TOTAL_KEY } from "../hooks/useOperationsTotal";
import { HomePage, InfoTile } from "./HomePage";

function variable(n: number): ReactorVariable {
  return {
    id: `VAR_${n}`,
    name: `Variable ${n}`,
    unit: "%",
    group: "SA1",
    group_name: "Grupo",
    min: 0,
    max: 100,
    nominal: 50,
    kind: "medida",
  };
}

interface Cache {
  variables?: ReactorVariable[];
  operations?: OperationPage;
}

/** Renderiza el Inicio con lo que haya en `cache` (sin nada, "cargando"). */
function renderHome(cache: Cache = {}) {
  const client = new QueryClient();
  if (cache.variables) client.setQueryData(VARIABLE_CATALOG_KEY, cache.variables);
  if (cache.operations) client.setQueryData(OPERATIONS_TOTAL_KEY, cache.operations);
  return renderToStaticMarkup(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<HomePage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const text = (html: string) => html.replace(/<[^>]+>/g, "");

/** Cada tarjeta y a donde lleva: data-card -> href. */
function cards(html: string): Record<string, string> {
  const links = html.matchAll(/<a\b[^>]*>/g);
  const out: Record<string, string> = {};
  for (const [tag] of links) {
    const card = /data-card="([^"]+)"/.exec(tag)?.[1];
    const href = /href="([^"]+)"/.exec(tag)?.[1];
    if (card && href) out[card] = href;
  }
  return out;
}

/** El contenido de un recuadro (data-stat="id"). */
function stat(html: string, id: string): string {
  const match = new RegExp(`<div[^>]*data-stat="${id}"[^>]*>(.*?)</div></div>`).exec(html);
  if (!match) throw new Error(`no hay recuadro ${id}`);
  return match[0];
}

describe("HomePage", () => {
  it("las tarjetas llevan a Tiempo Real, Historicos, Ayuda y Conozca el RA-0", () => {
    const html = renderHome();
    expect(cards(html)).toEqual({
      realtime: "/realtime",
      historicals: "/historicals",
      help: "/help",
      about: "/about",
    });
    expect(text(html)).toContain("Operación en tiempo real");
    expect(text(html)).toContain("Consultar históricos");
    expect(text(html)).toContain("Conozca el RA-0");
  });

  it("no tiene la tarjeta de Sugerencias (tarea 6.1)", () => {
    const html = renderHome();
    expect(text(html)).not.toMatch(/sugerencias/i);
    expect(Object.keys(cards(html))).toHaveLength(4);
  });

  it("los recuadros muestran los datos de la API", () => {
    const html = renderHome({
      variables: Array.from({ length: 34 }, (_, i) => variable(i)),
      operations: { items: [], total: 1250, page: 1, page_size: 1 },
    });
    expect(stat(html, "variables")).toContain('data-state="ready"');
    expect(text(stat(html, "variables"))).toContain("34");
    // Con el separador de miles del idioma.
    expect(text(stat(html, "operations"))).toContain("1.250");
    expect(text(stat(html, "sampling"))).toContain("1 Hz");
  });

  it("mientras cargan, los recuadros muestran una raya y no un cero", () => {
    const html = renderHome();
    expect(stat(html, "variables")).toContain('data-state="loading"');
    expect(stat(html, "operations")).toContain('data-state="loading"');
    expect(text(stat(html, "operations"))).toContain("—");
    expect(text(stat(html, "operations"))).not.toContain("0");
    // La frecuencia es fija: no espera a nadie.
    expect(stat(html, "sampling")).toContain('data-state="ready"');
  });

  describe("estado del reactor, con los textos del indicador del header", () => {
    afterEach(() => reactorStateStore.reset());

    function liveState(sermo: boolean): ReactorState {
      return {
        sermo,
        status: sermo ? "OPERACION" : "DETENIDO",
        updated_at: "2026-04-10T01:30:00Z",
        operation_id: sermo ? "OP-2026-001" : null,
        source_connected: true,
      };
    }

    it.each([
      [true, "on", "Reactor · EN OPERACIÓN"],
      [false, "off", "Reactor · DETENIDO"],
    ])("con sermo=%s muestra %s", (sermo, tone, label) => {
      reactorStateStore.setConnection("open");
      reactorStateStore.setLiveState(liveState(sermo));
      const html = renderHome();
      expect(html).toContain(`data-sermo="${tone}"`);
      expect(text(html)).toContain(label);
    });

    it("sin conexion no dice detenido", () => {
      // Sin sesion ni WebSocket el store queda en su estado inicial.
      const html = renderHome();
      expect(html).toContain('data-sermo="lost"');
      expect(text(html)).toContain("Reactor · SIN CONEXIÓN");
    });

    it("mientras conecta lo dice", () => {
      reactorStateStore.setConnection("connecting");
      const html = renderHome();
      expect(html).toContain('data-sermo="pending"');
      expect(text(html)).toContain("Reactor · CONECTANDO");
    });
  });

  it("deja el lugar de la foto con el aviso de pendiente", () => {
    const html = renderHome();
    expect(html).toContain('data-photo="pending"');
    expect(text(html)).toContain("Foto pendiente de autorización");
  });
});

describe("InfoTile", () => {
  it("con error muestra una raya y el aviso en lugar de la aclaracion", () => {
    const html = renderToStaticMarkup(
      <InfoTile id="operations" title="Operaciones" hint="aclaracion" value={{ status: "error" }} />,
    );
    expect(html).toContain('data-state="error"');
    expect(text(html)).toContain("—");
    expect(text(html)).toContain("No se pudo obtener el dato.");
    expect(text(html)).not.toContain("aclaracion");
  });
});
