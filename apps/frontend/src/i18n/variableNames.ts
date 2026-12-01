// Nombres de las senales y de sus grupos en el idioma de la interfaz (RF09,
// tarea 7.4). El backend los manda en espanol; aca se reemplazan por los de
// locales/<idioma>/variables.json, buscados por id (POTM4, POSBC1...) y por
// codigo de grupo (SBC, SCM...). Las unidades no se traducen.
//
// Se aplica una sola vez, al cargar el catalogo (useVariableCatalog): asi el
// selector, el grafico, el panel del nucleo, el valor instantaneo, los
// aria-label y el PNG exportado reciben el nombre ya traducido.
import i18n from "./index";
import { DEFAULT_LANGUAGE } from "./languages";
import type { ReactorVariable } from "@/types/reactor";

/** Texto de `key` en `language`; si no esta en ese idioma, en espanol; si
 *  tampoco, `fallback` (el nombre que mando el backend). */
function lookup(key: string, language: string, fallback: string): string {
  for (const lng of [language, DEFAULT_LANGUAGE]) {
    if (i18n.exists(key, { lng, ns: "variables", fallbackLng: false })) {
      return i18n.t(key, { lng, ns: "variables" });
    }
  }
  return fallback;
}

export function localizeVariable(variable: ReactorVariable, language: string): ReactorVariable {
  const nameKey = `variables.${variable.id}`;
  const groupKey = `groups.${variable.group}`;
  const name = lookup(nameKey, language, variable.name);
  const groupName = lookup(groupKey, language, variable.group_name);
  const spanishName = lookup(nameKey, DEFAULT_LANGUAGE, variable.name);
  const spanishGroup = lookup(groupKey, DEFAULT_LANGUAGE, variable.group_name);
  return {
    ...variable,
    name,
    group_name: groupName,
    // Se busca tambien por el nombre en espanol: alguien que conoce las
    // senales por su nombre de siempre las encuentra con la interfaz en
    // cualquier idioma.
    search_terms: [...new Set([spanishName, spanishGroup, variable.name, variable.group_name])],
  };
}

export function localizeCatalog(
  catalog: readonly ReactorVariable[],
  language: string,
): ReactorVariable[] {
  return catalog.map((variable) => localizeVariable(variable, language));
}
