// Layout: header verde + nav + footer institucional. Puerto directo de
// Shell.jsx del prototipo (misma estructura y clases), con react-router
// <Outlet/> en vez de children por prop y <NavLink> en vez de onNav().
// El indicador SERMO vive en su propio archivo (SermoIndicator.tsx) y el
// selector de idioma en components/ui/LanguageSelector.tsx (tarea 7.2).
// El aviso previo al cierre por inactividad (IdleWarningDialog, tarea 4.4)
// se monta aca: el AppShell esta en todas las pantallas con sesion.
import { Link, NavLink, Outlet } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useAuthContext } from "./providers/authContext";
import { SermoIndicator } from "./SermoIndicator";
import { IdleWarningDialog } from "@/features/auth/components/IdleWarningDialog";
import { IHelp, ILogOut } from "@/components/icons";
import { LanguageSelector } from "@/components/ui/LanguageSelector";

const NAV_ITEMS = [
  { to: "/realtime", labelKey: "nav.realtime" },
  { to: "/historicals", labelKey: "nav.historicals" },
  { to: "/help", labelKey: "nav.help" },
  { to: "/about", labelKey: "nav.about" },
];

const navlinkClass = ({ isActive }: { isActive: boolean }) =>
  "navlink" + (isActive ? " active" : "");

export function AppShell() {
  const { t } = useTranslation("common");
  // Siempre hay sesion: el AppShell solo se monta dentro de ProtectedRoute.
  const { user, logout } = useAuthContext();

  return (
    <div className="min-h-screen flex flex-col">
      {/* Header */}
      <header className="bg-green-header text-white">
        <div className="max-w-[1400px] mx-auto px-6 h-[64px] flex items-center justify-between gap-6">
          <div className="flex items-center gap-8">
            <Link
              to="/"
              className="text-white text-[26px] leading-none font-bold tracking-tight"
            >
              {t("appName")}
            </Link>
            <nav className="hidden md:flex items-center gap-1">
              {NAV_ITEMS.map((item) => (
                <NavLink key={item.to} to={item.to} className={navlinkClass}>
                  {t(item.labelKey)}
                </NavLink>
              ))}
            </nav>
          </div>

          <div className="flex items-center gap-5">
            <SermoIndicator />
            <LanguageSelector variant="menu" />
            {user && (
              <div className="hidden md:flex items-center gap-2 text-[13px]">
                <span className="text-white/85">
                  {t("nav.welcome")}, {user.fullName}
                </span>
              </div>
            )}
            {/* Atajo por icono: es <Link> y no <NavLink> a proposito, para no
                duplicar el aria-current="page" que ya pone el item de nav. */}
            <Link
              to="/help"
              className="text-white/70 hover:text-white"
              title={t("nav.help")}
            >
              <IHelp size={18} />
            </Link>
            {/* Navega al /logout del backend, que cierra la sesion del SSE y
                sigue al /logout de CAS, que vuelve a /login. Sin argumentos:
                logout() recibe el motivo, y no tiene que llegarle el evento
                del click. */}
            <button
              type="button"
              onClick={() => logout()}
              aria-label={t("nav.logout")}
              className="flex items-center gap-1.5 text-[13px] text-white/85 hover:text-white whitespace-nowrap"
            >
              <ILogOut size={14} />
              {/* Solo el icono en pantallas chicas, para que entre el
                  indicador SERMO. */}
              <span className="hidden sm:inline">{t("nav.logout")}</span>
            </button>
          </div>
        </div>
      </header>

      {/* Page */}
      <main className="flex-1">
        <div className="max-w-[1400px] mx-auto px-6 py-6">
          <Outlet />
        </div>
      </main>

      {/* Footer */}
      <footer className="border-t border-line bg-surface">
        <div className="max-w-[1400px] mx-auto px-6 py-3 flex items-center justify-between text-[11px] text-muted">
          <div>
            {t("footer.version")} · {t("institution")} · {t("faculty")}
          </div>
          <div className="font-mono">{t("footer.readOnly")}</div>
        </div>
      </footer>

      <IdleWarningDialog />
    </div>
  );
}
