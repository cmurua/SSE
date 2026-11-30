// Datos del RA-0 que muestra "Conozca el RA-0". Los textos estan en
// locales/{es,en,pt}/about.json; aca solo el orden y si cada dato de la ficha
// esta confirmado.
//
// Fuentes (se listan al pie de la pantalla, ver RA0_SOURCES):
//   [IS]   Informe de Seguridad del RA-0, RA0.GE.MAN.1, Capitulo 5 "El
//          Reactor", Rev. 4 (09/06/2023). Lo preparo el personal del RA-0.
//   [FCEFyN] Pagina del Laboratorio Reactor Nuclear en el sitio de la FCEFyN.
//   [OIEA] Research Reactor Database del OIEA, ficha RA-0 (codigo AR0003).
// Cada dato de la ficha se tomo del [IS]; los que tambien estan en la base del
// OIEA coinciden con el (salvo la potencia: ver `power`).
//
// Un dato con `confirmed: false` se ve como "A confirmar". Para publicarlo:
//   1. Agregar `facts.items.<id>.value` en los tres about.json.
//   2. Pasar su `confirmed` a true y anotar de donde sale.

export interface Ra0Fact {
  /** Clave en about.json: facts.items.<id>.label (y .value si esta confirmado). */
  id: string;
  confirmed: boolean;
}

export const RA0_FACTS: readonly Ra0Fact[] = [
  // [IS] objetivo (norma AR 4.2.1 "Diseno de Conjuntos Criticos") y 5.1;
  // [OIEA] tipo TANK.
  { id: "type", confirmed: true },
  // [IS] 5.4.1 y 5.6: 1 W en operacion normal, hasta 10 W en transitorios
  // (Licencia de Operacion). El [OIEA] registra 0,01 kW, que es el maximo.
  { id: "power", confirmed: true },
  // [IS] 5.4.1; [OIEA] 1e7.
  { id: "thermalFlux", confirmed: true },
  // [IS] 5.1 y 5.3.2.
  { id: "core", confirmed: true },
  // [IS] 5.1, 5.3.3 y 5.4.1 (19,71 % medido; 20 % nominal).
  { id: "fuel", confirmed: true },
  // [IS] 5.3.6.
  { id: "moderator", confirmed: true },
  // [IS] 5.1 y 5.6: el nucleo no tiene sistema de refrigeracion.
  { id: "coolant", confirmed: true },
  // [IS] 5.1 y 5.3.5.
  { id: "reflector", confirmed: true },
  // [IS] 5.3.4.
  { id: "controlRods", confirmed: true },
  // [IS] 5.5.5.
  { id: "shutdown", confirmed: true },
  // El [OIEA] dice 1965 (solo el ano) y el [IS] no trae la fecha: queda a
  // confirmar con el personal del RA-0.
  { id: "firstCriticality", confirmed: false },
  // Nombres propios, no datos tecnicos.
  { id: "location", confirmed: true },
  { id: "operator", confirmed: true },
];

// Listas de la pagina de la FCEFyN, en el orden de la pagina. Cada id es una
// clave de about.json: workLines.items.<id> y services.items.<id>.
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
];
