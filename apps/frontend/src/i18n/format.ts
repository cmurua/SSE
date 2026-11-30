// Formatos que dependen del idioma de la interfaz (ADR 0008): separadores de
// miles y decimales, y fechas. Reciben el idioma de i18next ("es", "en",
// "pt", o con region) y lo pasan a la variante regional de Intl.
//
// Lo que NO pasa por aca, a proposito:
// - Las horas van siempre en 24 h (14:05), tambien en ingles: es la
//   convencion de la consola del reactor y evita confundir AM y PM.
// - Las duraciones ("2h 05m", "01:02:03") se escriben igual en los tres
//   idiomas.
// - Los valores medidos y las marcas de los ejes usan siempre punto decimal,
//   igual que el CSV exportado, para que el numero no cambie de ancho ni de
//   forma segun el idioma.
import { DEFAULT_LANGUAGE, type Language, toLanguage } from "./languages";

const INTL_LOCALES: Record<Language, string> = {
  es: "es-AR",
  en: "en-US",
  pt: "pt-BR",
};

/** Locale de Intl para un idioma de la interfaz. Uno desconocido cae en el
 *  del idioma por defecto. */
export function intlLocale(language: string): string {
  return INTL_LOCALES[toLanguage(language) ?? DEFAULT_LANGUAGE];
}

// Crear un formateador de Intl es caro comparado con usarlo, y las pantallas
// formatean en cada render: se reutilizan por locale y opciones.
const numberFormats = new Map<string, Intl.NumberFormat>();
const dateFormats = new Map<string, Intl.DateTimeFormat>();

function cached<T>(cache: Map<string, T>, key: string, create: () => T): T {
  let value = cache.get(key);
  if (!value) {
    value = create();
    cache.set(key, value);
  }
  return value;
}

/** Numero con los separadores del idioma: 7500.5 -> "7.500,5" en es,
 *  "7,500.5" en en. */
export function formatNumber(
  value: number,
  language: string,
  options: Intl.NumberFormatOptions = {},
): string {
  const locale = intlLocale(language);
  const format = cached(numberFormats, `${locale}|${JSON.stringify(options)}`, () =>
    new Intl.NumberFormat(locale, options),
  );
  return format.format(value);
}

function formatDateTime(
  date: Date,
  language: string,
  options: Intl.DateTimeFormatOptions,
): string {
  if (Number.isNaN(date.getTime())) return "—";
  const locale = intlLocale(language);
  const format = cached(dateFormats, `${locale}|${JSON.stringify(options)}`, () =>
    new Intl.DateTimeFormat(locale, options),
  );
  return format.format(date);
}

/** Fecha con dia, mes y anio en el orden del idioma: "09/04/2026" en es y
 *  pt, "04/09/2026" en en. Sin `timeZone`, en la hora local del navegador. */
export function formatDate(date: Date, language: string, timeZone?: string): string {
  return formatDateTime(date, language, {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
}

/** Hora del dia en 24 h, "22:30" en todos los idiomas. */
export function formatTimeOfDay(date: Date, language: string, timeZone?: string): string {
  return formatDateTime(date, language, {
    timeZone,
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
}
