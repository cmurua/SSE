// Se renderiza a HTML con react-dom/server, como LoginPage.test.tsx: el
// proyecto no tiene jsdom. <Navigate> navega en un efecto, que en un render
// estatico no corre: se reemplaza por una marca con su destino.
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AuthContext, type AuthContextValue } from "./providers/authContext";
import { ProtectedRoute } from "./ProtectedRoute";

vi.mock("react-router-dom", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-router-dom")>()),
  Navigate: ({ to, replace }: { to: string; replace?: boolean }): ReactNode => (
    <output data-navigate={to} data-replace={String(Boolean(replace))} />
  ),
}));

const ANONYMOUS: AuthContextValue = {
  status: "anonymous",
  user: null,
  error: null,
  login: vi.fn(),
  logout: vi.fn(),
  idle: { warning: false, closesAt: null, stayConnected: vi.fn() },
};

function renderAt(url: string, auth: Partial<AuthContextValue> = {}) {
  return renderToStaticMarkup(
    <AuthContext.Provider value={{ ...ANONYMOUS, ...auth }}>
      <MemoryRouter initialEntries={[url]}>
        <Routes>
          <Route element={<ProtectedRoute />}>
            <Route path="/realtime" element={<p>pantalla privada</p>} />
            <Route path="/historicals/:operationId" element={<p>pantalla privada</p>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  );
}

describe("ProtectedRoute", () => {
  it("mientras verifica la sesion muestra la espera, sin redirigir ni mostrar la ruta", () => {
    const html = renderAt("/realtime", { status: "loading" });

    expect(html).toContain('<span role="status">Verificando sesión…</span>');
    expect(html).not.toContain("data-navigate");
    expect(html).not.toContain("pantalla privada");
  });

  it("sin sesion redirige al login con la ruta pedida", () => {
    expect(renderAt("/realtime")).toBe(
      '<output data-navigate="/login?to=%2Frealtime" data-replace="true"></output>',
    );
  });

  it("conserva la query de la ruta pedida", () => {
    expect(renderAt("/historicals/OP-1?page=2")).toBe(
      '<output data-navigate="/login?to=%2Fhistoricals%2FOP-1%3Fpage%3D2" data-replace="true"></output>',
    );
  });

  it("sin sesion porque fallo la verificacion, tambien va al login", () => {
    // El login muestra el aviso de que no se pudo verificar la sesion.
    const html = renderAt("/realtime", { error: new Error("backend caido") });

    expect(html).toBe('<output data-navigate="/login?to=%2Frealtime" data-replace="true"></output>');
  });

  it("con sesion muestra la ruta", () => {
    const html = renderAt("/realtime", {
      status: "authenticated",
      user: { id: "1", names: "Ada", lastNames: "Lovelace", fullName: "Ada Lovelace" },
    });

    expect(html).toBe("<p>pantalla privada</p>");
  });
});
