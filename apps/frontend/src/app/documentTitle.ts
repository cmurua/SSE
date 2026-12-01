// Titulo de la pestana del navegador (tarea 7.3). Nombra la pantalla y sigue
// al idioma: "Historicos · SSE", "Real Time · SSE". Sirve para ubicarse con
// varias pestanas abiertas y es una pauta de accesibilidad (WCAG 2.4.2:
// cada pagina con un titulo que la describa). index.html trae solo el de
// arranque, que se reemplaza apenas carga la app.

/** Primer tramo de la ruta -> clave de common.json con el nombre de la
 *  pantalla. El detalle de una operacion (/historicals/OP-...) y cada seccion
 *  de la Ayuda (/help/glosario) toman el de su pantalla. */
const SECTION_KEYS: Record<string, string> = {
  realtime: "nav.realtime",
  historicals: "nav.historicals",
  help: "nav.help",
  about: "nav.about",
};

type Translate = (key: string) => string;

export function documentTitle(pathname: string, t: Translate): string {
  const section = pathname.split("/").filter(Boolean)[0] ?? "";
  const key = SECTION_KEYS[section];
  // Inicio, el login y cualquier otra ruta: el nombre completo del sistema.
  if (key === undefined) return `${t("appName")} — ${t("appLong")} · RA-0`;
  return `${t(key)} · ${t("appName")}`;
}
