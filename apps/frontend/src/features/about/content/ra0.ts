// Datos del RA-0 que muestra "Conozca el RA-0". Los textos estan en
// locales/{es,en,pt}/about.json; aca solo que se muestra y en que orden.
//
// Fuentes (se listan al pie de la pantalla, ver RA0_SOURCES):
//   [IS]     Informe de Seguridad del RA-0, RA0.GE.MAN.1, Capitulo 5 "El
//            Reactor", Rev. 4 (09/06/2023). Lo preparo el personal del RA-0.
//   [FCEFyN] Pagina del Laboratorio Reactor Nuclear en el sitio de la FCEFyN.
//   [OIEA]   Research Reactor Database del OIEA, ficha RA-0 (codigo AR0003).
//   [NOTA]   Argentina.gob.ar, "RA-0, el reactor multifacetico que encontro su
//            lugar en el ambito universitario" (23/08/2023).
//
// Si aparece un dato mejor, se corrige el texto en los tres about.json y se
// anota aca de donde sale.

/** Cifras clave, debajo de la foto: about.json highlights.<id>. */
export const RA0_HIGHLIGHTS: readonly string[] = ["power", "thermalFlux", "fuel", "moderator"];

/** Ficha tecnica, en orden: about.json facts.items.<id>.label y .value. */
export const RA0_FACTS: readonly string[] = [
  // [IS] objetivo (norma AR 4.2.1 "Diseno de Conjuntos Criticos") y 5.1;
  // [OIEA] tipo TANK.
  "type",
  // [IS] 5.4.1 y 5.6: 1 W en operacion normal, hasta 10 W en transitorios
  // (Licencia de Operacion). El [OIEA] registra 0,01 kW, que es el maximo.
  "power",
  // [IS] 5.4.1; [OIEA] 1e7.
  "thermalFlux",
  // [IS] 5.1 y 5.3.2.
  "core",
  // [IS] 5.1, 5.3.3 y 5.4.1 (19,71 % medido; 20 % nominal).
  "fuel",
  // [IS] 5.3.6.
  "moderator",
  // [IS] 5.1 y 5.6: el nucleo no tiene sistema de refrigeracion.
  "coolant",
  // [IS] 5.1 y 5.3.5.
  "reflector",
  // [IS] 5.3.4.
  "controlRods",
  // [IS] 5.5.5.
  "shutdown",
  // [OIEA]: 1965, en Constituyentes. En Cordoba llego a critico el
  // 23/08/1971 [NOTA]; eso va en la historia.
  "firstCriticality",
  // Nombres propios.
  "location",
  "operator",
];

/** Linea de tiempo: about.json history.items.<id>.when y .text. Sale de la
 *  [NOTA], salvo 1965, que es el ano del [OIEA]. */
export const RA0_HISTORY: readonly string[] = [
  "constituyentes",
  "agreement",
  "cordoba",
  "lima",
  "return",
  "today",
];

// Listas de la pagina de la [FCEFyN], en el orden de la pagina. Cada id es
// una clave de about.json: workLines.items.<id> y services.items.<id>.
export const RA0_WORK_LINES: readonly string[] = [
  "instrumentation",
  "ictProject",
  "environmental",
  "safetyReviews",
  "licensing",
  "safeguards",
];

export const RA0_SERVICES: readonly string[] = [
  "training",
  "environmental",
  "software",
  "ra4",
  "theses",
  "technicalSchools",
];

export interface Ra0Source {
  /** Clave en about.json: sources.items.<id>. */
  id: string;
  /** Enlace publico, si lo hay. */
  url?: string;
}

export const RA0_SOURCES: readonly Ra0Source[] = [
  { id: "safetyReport" },
  {
    id: "fcefyn",
    url: "https://fcefyn.unc.edu.ar/facultad/secretarias/investigacion-y-desarrollo/laboratorios/reactor-nuclear/",
  },
  { id: "iaea", url: "https://nucleus.iaea.org/rrdb/" },
  {
    id: "news",
    url: "https://www.argentina.gob.ar/noticias/ra-0-el-reactor-multifacetico-que-encontro-su-lugar-en-el-ambito-universitario",
  },
];
