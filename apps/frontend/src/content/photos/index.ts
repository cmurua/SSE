// Fotos del RA-0 que muestra la interfaz (Inicio y "Conozca el RA-0").
//
// Cada una vale null mientras no haya permiso para publicarla, y en su lugar
// se ve un recuadro gris con el aviso "Foto pendiente de autorizacion" (ver
// components/ui/Photo.tsx). Para sumar una, guardar el archivo en esta
// carpeta (JPG o WebP, idealmente por debajo de 200 KB) e importarlo en lugar
// del null; Vite le agrega un hash al nombre al compilar:
//
//   import controlRoom from "./sala-control.jpg";
//   export const RA0_PHOTOS: Ra0Photos = { controlRoom };
//
// El texto alternativo y el epigrafe estan en common.json (photos.*).
export type Ra0PhotoId = "controlRoom";

export type Ra0Photos = Record<Ra0PhotoId, string | null>;

export const RA0_PHOTOS: Ra0Photos = {
  // Sala de control. La del prototipo (docs/design/frontend-prototype/assets/
  // ra0-control-room.png) muestra personas y no se sabe si se puede usar.
  controlRoom: null,
};
