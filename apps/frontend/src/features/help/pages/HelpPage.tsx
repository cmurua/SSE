// Pantalla de Ayuda (manual de usuario, RF07). Por ahora muestra las cuatro
// secciones una debajo de la otra; las pestanas, las rutas por seccion
// (/help/:section) y el glosario en dos columnas se portan de Help.jsx en la
// tarea 6.3. El contenido vive en src/content/help/ (ver helpContent.ts).
import { useTranslation } from "react-i18next";
import { HelpMarkdown } from "../components/HelpMarkdown";
import { HELP_SECTIONS, getHelpSection } from "../services/helpContent";

export function HelpPage() {
  const { t, i18n } = useTranslation("common");

  return (
    <div className="space-y-5">
      <div className="banner">{t("help.title")}</div>
      {HELP_SECTIONS.map((section) => {
        const { markdown, language } = getHelpSection(section, i18n.language);
        return (
          <section key={section} id={section} lang={language} className="card p-7">
            <HelpMarkdown markdown={markdown} />
          </section>
        );
      })}
    </div>
  );
}
