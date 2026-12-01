// Fotos del RA-0 que muestra la interfaz. Publicadas con autorizacion del
// equipo del SSE (tarea 7.3): ya circulan en internet.
//
// Para sumar o cambiar una: guardar el archivo en esta carpeta en WebP, de no
// mas de 200 KB (1600 px de ancho alcanza), e importarlo aca. Vite le agrega
// un hash al nombre al compilar. El texto alternativo y el epigrafe van en
// common.json (photos.<id>) en los tres idiomas.
import controlConsole from "./consola-control.webp";
import controlRoom from "./sala-control.webp";

export type Ra0PhotoId = "controlRoom" | "controlConsole";

export const RA0_PHOTOS: Record<Ra0PhotoId, string> = {
  // Sala de control, con personal en la consola anterior. Va en Inicio.
  controlRoom,
  // Consola de control actual, sin personas. Va en Conozca el RA-0.
  controlConsole,
};
