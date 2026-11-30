// Rutas de la pantalla de Ayuda: una por seccion, /help/<id>, con el id igual
// al nombre del archivo .md (ver helpContent.ts). Asi otras pantallas pueden
// enlazar a una seccion puntual, por ejemplo helpPath("glosario").
import { HELP_SECTIONS, type HelpSectionId } from "./helpContent";

// Adonde lleva /help sin seccion, o una seccion que no existe.
export const HELP_DEFAULT_SECTION: HelpSectionId = "introduccion";

export function helpPath(section: HelpSectionId): string {
  return `/help/${section}`;
}

// El parametro :section de la URL, si es una seccion conocida; si no,
// undefined y la pantalla redirige a la seccion por defecto.
export function parseHelpSection(param: string | undefined): HelpSectionId | undefined {
  return HELP_SECTIONS.find((section) => section === param);
}

export type HelpRoute = { section: HelpSectionId } | { redirectTo: string };

// Que hace la pantalla segun el parametro :section: mostrar esa seccion o, si
// falta (/help) o no existe, redirigir a la seccion por defecto. Es la unica
// regla de redireccion de la Ayuda y esta aparte para poder probarla:
// <Navigate> navega en un efecto, que en los tests (render estatico, sin DOM)
// no corre.
export function resolveHelpRoute(param: string | undefined): HelpRoute {
  const section = parseHelpSection(param);
  return section ? { section } : { redirectTo: helpPath(HELP_DEFAULT_SECTION) };
}

// El PDF esta en public/: Vite lo sirve tal cual, sin hash, bajo la base de
// la app. Por ahora existe solo en espanol (las traducciones son la tarea 7.5).
export const MANUAL_PDF_URL = `${import.meta.env.BASE_URL}manual/manual-usuario-sse.pdf`;
