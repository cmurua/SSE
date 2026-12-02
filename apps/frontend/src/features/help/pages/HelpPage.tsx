// Pantalla de Ayuda (manual de usuario, RF07). Puerto de Help.jsx del
// prototipo sin la pestana de reportes (RF08 fuera de alcance, tarea 6.1).
// En el prototipo la pestana era un useState; aca cada seccion tiene su ruta
// (/help/<id>, ver helpRoutes.ts) para poder enlazarla desde otras pantallas,
// y las pestanas son <NavLink>. El contenido vive en src/content/help/ (ver
// helpContent.ts) y el nombre de cada pestana es el titulo `#` de su archivo.
// El mismo contenido se ofrece como manual en PDF (RF07, tarea 6.6), generado
// con scripts/docs/build_manual.sh.
import { Navigate, NavLink, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { HelpMarkdown } from "../components/HelpMarkdown";
import {
  HELP_GLOSSARY_SECTION,
  HELP_SECTIONS,
  getHelpSection,
  getHelpSectionTitle,
} from "../services/helpContent";
import { helpPath, manualPdfUrl, resolveHelpRoute } from "../services/helpRoutes";

const tabClass = ({ isActive }: { isActive: boolean }) =>
  "py-4 px-3 text-[13px] font-medium border-b-2 -mb-px text-center transition-colors " +
  (isActive
    ? "border-[var(--ink)] text-[var(--ink)] bg-surface-hover"
    : "border-transparent text-muted hover:text-[var(--ink)]");

export function HelpPage() {
  const { t, i18n } = useTranslation("help");
  const route = resolveHelpRoute(useParams().section);

  // Sin seccion (/help) o con una que no existe: a la Introduccion.
  if ("redirectTo" in route) return <Navigate to={route.redirectTo} replace />;
  const { section } = route;

  const { markdown, language } = getHelpSection(section, i18n.language);

  return (
    <div className="space-y-5">
      <div className="banner">{t("title")}</div>

      <div className="flex justify-end">
        <a href={manualPdfUrl(i18n.language)} download className="btn-ghost" data-manual-pdf>
          {t("downloadManual")}
        </a>
      </div>

      <div className="card overflow-hidden">
        <nav aria-label={t("sections")} className="grid grid-cols-4 border-b border-line">
          {HELP_SECTIONS.map((id) => {
            const tab = getHelpSection(id, i18n.language);
            return (
              <NavLink key={id} to={helpPath(id)} className={tabClass} lang={tab.language}>
                {getHelpSectionTitle(tab.markdown) ?? id}
              </NavLink>
            );
          })}
        </nav>

        <section id={section} lang={language} className="p-7">
          <HelpMarkdown
            markdown={markdown}
            hideTitle
            glossary={section === HELP_GLOSSARY_SECTION}
          />
        </section>
      </div>
    </div>
  );
}
