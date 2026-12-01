// Fotos del RA-0 que muestra la interfaz. Publicadas con autorizacion del
// equipo del SSE (tarea 7.3): ya circulan en internet.
//
// Para sumar o cambiar una: guardar el archivo en esta carpeta en WebP, de no
// mas de 200 KB (1600 px de ancho alcanza), e importarlo aca. Vite le agrega
// un hash al nombre al compilar. El texto alternativo y el epigrafe van en
// common.json (photos.<id>) en los tres idiomas.
import controlConsole from "./consola-control.webp";
import controlRoom from "./sala-control.webp";
import locationMap from "./ra0-ubicacion.webp";

export type Ra0PhotoId = "controlRoom" | "controlConsole";

export const RA0_PHOTOS: Record<Ra0PhotoId, string> = {
  // Sala de control, con personal en la consola anterior. Va en Inicio.
  controlRoom,
  // Consola de control actual, sin personas. Va en Conozca el RA-0.
  controlConsole,
};

// Mapa de Ciudad Universitaria con la ubicacion del RA-0 (Conozca el RA-0).
// Imagen fija armada con teselas de OpenStreetMap (zoom 16) y un pin en la
// direccion de la licencia de operacion, Av. Velez Sarsfield 1600
// (-31.4342, -64.1948). La licencia ODbL pide citar "© OpenStreetMap
// contributors" junto al mapa: va en el epigrafe (about.json location).
export const RA0_LOCATION_MAP: string = locationMap;
