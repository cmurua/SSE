// Se renderiza a HTML con react-dom/server, como el resto de las pantallas: el
// proyecto no tiene jsdom, asi que no hay clics. El boton es un link cuyo href
// es la URL a la que navega login(to), y eso es lo que se mira; que login()
// navegue a esa URL se prueba en app/providers/authSession.test.ts.
//
// <Navigate> navega en un efecto, que en un render estatico no corre: se
// reemplaza por una marca con su destino.
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import i18n from "@/i18n";
import { AuthContext, type AuthContextValue } from "@/app/providers/authContext";
import { authApi } from "../services/authApi";
import { LoginPage } from "./LoginPage";

vi.mock("react-router-dom", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-router-dom")>()),
  Navigate: ({ to, replace }: { to: string; replace?: boolean }): ReactNode => (
    <output data-navigate={to} data-replace={String(Boolean(replace))} />
  ),
}));

afterEach(async () => {
  await i18n.changeLanguage("es");
});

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
          <Route path="/login" element={<LoginPage />} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  );
}

/** El boton de ingreso: href (si es link) y texto. */
function submit(html: string) {
  const match = /<(a|button) ([^>]*class="btn-dark[^"]*"[^>]*)>([^<]*)<\/\1>/.exec(html);
  if (!match) return null;
  const [, tag, attrs, text] = match;
  return {
    tag,
    href: /href="([^"]*)"/.exec(attrs)?.[1]?.replaceAll("&amp;", "&"),
    disabled: / disabled=""/.test(attrs),
    text,
  };
}

/** Texto del aviso de error, o null si no hay. */
function alertText(html: string) {
  const body = /<div role="alert"[^>]*>([\s\S]*?)<\/div>/.exec(html)?.[1];
  return body === undefined ? null : body.replace(/<[^>]+>/g, "");
}

describe("LoginPage", () => {
  it("muestra el layout del prototipo con el boton de la cuenta UNC", () => {
    const html = renderAt("/login");

    expect(html).toContain('<h1 id="login-title"');
    expect(html).toContain(">Iniciar sesión</h1>");
    expect(html).toContain("Sistema de Soporte a la Enseñanza");
    expect(html).toContain("Universidad Nacional de Córdoba");
    expect(html).toContain("Reactor Nuclear de Investigación");
    expect(submit(html)?.text).toBe("Ingresar con cuenta UNC");
    expect(html).toContain("Autenticador de la UNC");
    expect(html).not.toContain('type="password"');
  });

  it("muestra el selector de idioma con las tres banderas", () => {
    const html = renderAt("/login");

    expect(html).toContain('data-language-selector="flags"');
    expect(html.match(/data-flag="/g)).toHaveLength(3);
  });

  it("sigue al idioma elegido", async () => {
    await i18n.changeLanguage("pt");

    expect(submit(renderAt("/login"))?.text).toBe("Entrar com conta UNC");
  });

  it("el boton lleva al login del backend con la ruta de ?to=", () => {
    const button = submit(renderAt("/login?to=%2Fhistoricals%2FOP-1%3Fpage%3D2"));

    expect(button?.tag).toBe("a");
    expect(button?.href).toBe(authApi.loginUrl("/historicals/OP-1?page=2"));
    expect(button?.href).toBe("/api/v1/auth/login?to=%2Fhistoricals%2FOP-1%3Fpage%3D2");
  });

  it("sin ?to= el boton vuelve al inicio", () => {
    expect(submit(renderAt("/login"))?.href).toBe(authApi.loginUrl("/"));
  });

  it.each(["https://sitio.com", "//sitio.com", "/api/v1/auth/logout", "/x/../api/v1/auth/me"])(
    "ignora el ?to= ajeno %j y vuelve al inicio",
    (to) => {
      const html = renderAt(`/login?${new URLSearchParams({ to })}`);

      expect(submit(html)?.href).toBe(authApi.loginUrl("/"));
    },
  );

  it.each([
    ["cas_rejected", "No se pudo completar el ingreso, intentá de nuevo."],
    ["cas_unavailable", "El Autenticador de la UNC no está disponible."],
    ["session_expired", "Se cerró la sesión. Ingresá nuevamente."],
  ])("con ?error=%s muestra su mensaje", (error, message) => {
    const html = renderAt(`/login?error=${error}&to=%2Frealtime`);

    expect(alertText(html)).toBe(message);
    expect(submit(html)?.href).toBe(authApi.loginUrl("/realtime"));
  });

  it("sin ?error= o con uno desconocido no muestra aviso", () => {
    expect(alertText(renderAt("/login"))).toBeNull();
    expect(alertText(renderAt("/login?error=otro"))).toBeNull();
  });

  it.each([
    ["es", "Su sesión se cerró por inactividad."],
    ["en", "Your session was closed due to inactivity."],
    ["pt", "Sua sessão foi encerrada por inatividade."],
  ])("con ?reason=idle muestra el cierre por inactividad (%s)", async (lng, message) => {
    await i18n.changeLanguage(lng);
    const html = renderAt("/login?reason=idle");

    expect(alertText(html)).toBe(message);
    // Vuelve al inicio, como despues de cualquier logout.
    expect(submit(html)?.href).toBe(authApi.loginUrl("/"));
  });

  it("con ?reason= desconocido no muestra aviso", () => {
    expect(alertText(renderAt("/login?reason=otro"))).toBeNull();
  });

  it("si no se pudo verificar la sesion, lo avisa", () => {
    const html = renderAt("/login", { error: new Error("backend caido") });

    expect(alertText(html)).toBe(
      "No se pudo verificar la sesión. Recargá la página para intentar de nuevo.",
    );
  });

  it("el motivo de ?error= tiene prioridad sobre el de la sesion", () => {
    const html = renderAt("/login?error=cas_unavailable", { error: new Error("backend caido") });

    expect(alertText(html)).toBe("El Autenticador de la UNC no está disponible.");
  });

  it("mientras verifica la sesion, el boton espera deshabilitado", () => {
    const button = submit(renderAt("/login", { status: "loading" }));

    expect(button).toEqual({
      tag: "button",
      href: undefined,
      disabled: true,
      text: "Verificando sesión…",
    });
  });

  const AUTHENTICATED: Partial<AuthContextValue> = {
    status: "authenticated",
    user: { id: "1", names: "Ada", lastNames: "Lovelace", fullName: "Ada Lovelace" },
  };

  it("con sesion, redirige a la ruta de ?to=", () => {
    const html = renderAt("/login?to=%2Fhistoricals%2FOP-1%3Fpage%3D2", AUTHENTICATED);

    expect(html).toBe(
      '<output data-navigate="/historicals/OP-1?page=2" data-replace="true"></output>',
    );
  });

  it("con sesion y sin ?to=, redirige al inicio", () => {
    expect(renderAt("/login", AUTHENTICATED)).toBe(
      '<output data-navigate="/" data-replace="true"></output>',
    );
  });

  it.each(["https://sitio.com", "//sitio.com", "/api/v1/auth/logout"])(
    "con sesion, ignora el ?to= ajeno %j y redirige al inicio",
    (to) => {
      const html = renderAt(`/login?${new URLSearchParams({ to })}`, AUTHENTICATED);

      expect(html).toBe('<output data-navigate="/" data-replace="true"></output>');
    },
  );
});
