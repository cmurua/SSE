// Guarda de las rutas privadas: todas salvo /login. Envuelve al AppShell en
// routes.tsx.
//
// Mientras AuthProvider pregunta a GET /auth/me no se sabe si hay sesion:
// redirigir ahi mandaria al login a quien recarga la pagina con sesion. Sin
// sesion, lleva al login con la ruta pedida en `?to=`, para volver a ella
// despues de ingresar.
import { useTranslation } from "react-i18next";
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuthContext } from "./providers/authContext";
import { loginPageUrl } from "./providers/authSession";

export function ProtectedRoute() {
  const { t } = useTranslation("auth");
  const { status } = useAuthContext();
  const location = useLocation();

  if (status === "loading") {
    return (
      <div className="min-h-screen flex items-center justify-center text-[13px] text-muted">
        <span role="status">{t("checkingSession")}</span>
      </div>
    );
  }
  if (status === "anonymous") return <Navigate to={loginPageUrl(location)} replace />;
  return <Outlet />;
}
