// Datos del RA-0 que muestra "Conozca el RA-0". Los datos tecnicos los tiene
// que validar el personal del RA-0 antes de publicarse: los del prototipo
// (About.jsx) eran de muestra.
//
// Mientras un dato no este validado, la pantalla muestra "A confirmar" en
// lugar del valor. Para publicar uno:
//   1. Agregar `facts.items.<id>.value` en locales/{es,en,pt}/about.json.
//   2. Pasar su `validated` a true.
// Para las lineas de uso didactico: agregar el id a RA0_TEACHING_LINES y el
// texto en `teaching.lines.<id>` de los tres about.json. Con la lista vacia
// se muestra el aviso `teaching.pending`.

export interface Ra0Fact {
  /** Clave en about.json: facts.items.<id>.label (y .value si esta validado). */
  id: string;
  validated: boolean;
}

export const RA0_FACTS: readonly Ra0Fact[] = [
  { id: "type", validated: false },
  { id: "power", validated: false },
  { id: "fuel", validated: false },
  { id: "moderator", validated: false },
  { id: "coolant", validated: false },
  { id: "firstCriticality", validated: false },
  // Nombres propios, no datos tecnicos: no necesitan validacion.
  { id: "location", validated: true },
  { id: "operator", validated: true },
];

/** Ids de `teaching.lines.<id>` en about.json, en el orden en que se listan. */
export const RA0_TEACHING_LINES: readonly string[] = [];
