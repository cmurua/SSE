# ADR 0008 — Interfaz multilenguaje: idiomas, deteccion y organizacion de los textos

## Estado
Aceptado. Cierra la tarea 7.1 y es la base de las tareas 7.2 a 7.5
(Milestone 7).

## Contexto
RF09 pide la interfaz en mas de un idioma. Hasta ahora el frontend tenia
i18next con espanol e ingles, pero:

- El idioma estaba fijo en `es`: no habia deteccion ni forma de recordar
  una eleccion.
- Todas las claves vivian en un solo archivo, `common.json`, que crecia con
  cada pantalla.
- Los textos en espanol estaban sin tildes.
- Los numeros se formateaban con `"es-AR"` o `"en-US"` elegidos a mano en
  cada lugar, y las fechas con un formato fijo (`AAAA-MM-DD`).
- Nada controlaba que un idioma tuviera todas las claves del otro.

El login va a ser con CAS (ADR 0003, tarea 1.8): el navegador sale del sitio
hacia el Autenticador de la UNC y vuelve. La eleccion de idioma tiene que
sobrevivir a ese viaje.

## Decision

### Idiomas
**Espanol (`es`), ingles (`en`) y portugues (`pt`). El espanol es el idioma
por defecto y el de respaldo**: si falta una clave en otro idioma se muestra
en espanol, y es la referencia contra la que se comparan los demas.

Las traducciones al ingles y al portugues las genera Claude durante el
desarrollo (D6). No hay traductores humanos ni un servicio de traduccion: los
textos viven en el repositorio y se revisan como cualquier otro cambio.

### Deteccion
Al cargar la app el idioma se elige en este orden:

1. **La preferencia guardada** en `localStorage` (clave `sse.language`). Se
   usa `localStorage` y no `sessionStorage` ni una cookie porque sobrevive a
   la redireccion a CAS y a cerrar la pestana, y el backend no necesita
   saber el idioma.
2. **Los idiomas del navegador** (`navigator.languages`), en orden. Se toma
   el idioma base: `pt-BR` y `pt-PT` son `pt`.
3. **Espanol.**

Solo se guarda lo que el usuario elige con el selector (`setLanguage`, tarea
7.2). El idioma detectado del navegador no se guarda, asi un cambio en la
configuracion del navegador sigue aplicandose mientras el usuario no haya
elegido.

La deteccion es propia (`src/i18n/languages.ts`) y no usa
`i18next-browser-languagedetector`: son pocas lineas, se prueban como
funciones puras y no suman una dependencia.

`<html lang>` se actualiza en cada cambio de idioma, para que los lectores de
pantalla pronuncien bien y el navegador no ofrezca traducir una pagina que ya
esta en el idioma del usuario.

### Organizacion de las claves
Un archivo por idioma y por funcionalidad, en
`apps/frontend/src/i18n/locales/<idioma>/<namespace>.json`:

| Namespace | Contenido |
|---|---|
| `common` | Lo compartido: nombre de la app, navegacion, SERMO, pie de pagina, y el visor de operaciones y el grafico, que usan Tiempo Real e Historicos por igual. |
| `auth` | Login. Vacio hasta que exista la pantalla. |
| `home` | Pantalla de Inicio (tarea 6.4). |
| `realtime` | Pantalla de Tiempo Real. |
| `historicals` | Listado y detalle de operaciones. |
| `help` | Pantalla de Ayuda. El instructivo en si va en Markdown (`src/content/help/<idioma>/`, tarea 6.2). |
| `about` | "Conozca el RA-0" (tarea 6.4): presentacion, ficha tecnica y lineas de uso didactico. |
| `variables` | Nombres de las senales y de sus grupos, por id (`POTM4`) y por codigo de grupo (`SBC`). Se aplican al cargar el catalogo (`src/i18n/variableNames.ts`, tarea 7.4). |

Cada componente pide su namespace (`useTranslation("historicals")`) y las
claves compartidas con prefijo (`t("common:viewer.export.png")`). Los
archivos se cargan todos al compilar con `import.meta.glob`: agregar un
idioma o un namespace es agregar archivos, sin tocar `index.ts`.

### Formatos
`src/i18n/format.ts` concentra lo que depende del idioma, con `Intl` y una
variante regional por idioma: `es-AR`, `en-US` y `pt-BR`.

- **Numeros** (cantidades, minutos, segundos): separadores del idioma,
  `7.500,5` en es y pt, `7,500.5` en en.
- **Fechas**: dia, mes y anio en el orden del idioma, `09/04/2026` en es y
  pt, `04/09/2026` en en. Las de las operaciones siguen en hora de Cordoba.

Quedan fuera a proposito:

- **Horas**: siempre en 24 h, tambien en ingles. Es la convencion de la
  consola del reactor y evita confundir AM y PM.
- **Duraciones** (`2h 05m`, `01:02:03`): se escriben igual en los tres
  idiomas. `Intl.DurationFormat` daria `2 h 5 min` o `2h 5m` segun el
  idioma sin ganar claridad, y perderia el ancho fijo que hoy evita que la
  franja de la operacion salte mientras corre el reloj.
- **Valores medidos y marcas de los ejes**: siempre con punto decimal, igual
  que el CSV exportado. Asi el numero no cambia de ancho ni de forma segun el
  idioma y lo que se lee en pantalla coincide con lo que se exporta.
- **Nombres propios** (Universidad Nacional de Cordoba, la facultad, RA-0,
  SERMO) y **unidades** no se traducen.

### Controles automaticos
`src/i18n/locales.test.ts` falla si:

- un idioma no tiene un archivo por cada namespace, o hay una carpeta de un
  idioma que la app no declara;
- una clave existe en espanol y falta en otro idioma, o al reves;
- un texto esta vacio;
- una traduccion pierde o agrega una variable (`{{id}}`) o una etiqueta
  (`<n>`) del texto en espanol.

## Consecuencias
- Agregar una clave obliga a agregarla en los tres idiomas en el mismo
  cambio; si no, el test falla.
- El portugues queda completo desde ahora. La tarea 7.5 revisa todas las
  pantallas en los tres idiomas.
- Desde la tarea 7.3, una regla de lint (`no-restricted-syntax` en
  `eslint.config.js`) marca el texto suelto en el JSX y los `aria-label`,
  `title`, `alt` y `placeholder` escritos a mano, fuera de los tests.
- Si algun dia el backend necesita el idioma (por ejemplo, para mensajes de
  error o mails), habra que mandarlo en cada request (`Accept-Language`); hoy
  el backend no devuelve textos que se muestren tal cual (tarea 7.3).

## Actualizacion (tarea 7.3)

Al extraer los ultimos textos se fijaron estos criterios:

- **Los datos no se traducen.** Lo que el backend guarda y devuelve como
  dato (el nombre de una operacion, el operador, las notas, incluidos los
  valores por defecto "Operacion 30/11/2026 19:49", "Desconocido" y la nota
  automatica) se muestra tal como esta guardado, en cualquier idioma. Se
  traduce la interfaz: textos, nombres de las variables (tarea 7.4) y el
  instructivo (tarea 7.5).
- **Errores.** Lo que ve el usuario sale del status HTTP o del codigo de
  error, con una clave de i18n. Los mensajes que solo ven los
  desarrolladores (excepciones, `console`) quedan en espanol.
- **Titulo de la pestana.** Cada pantalla pone el suyo, traducido
  ("Historicos · SSE"), con `src/app/documentTitle.ts`.
- **Estado del reactor.** La interfaz muestra el estado ("EN OPERACION",
  "DETENIDO"...) y no el nombre de la senal (SERMO), que no le dice nada a
  quien no conoce el reactor. SERMO queda explicado en el instructivo.

## Actualizacion (tarea 7.4)

- **Nombres de las senales.** El backend los sigue mandando en espanol, con
  tildes desde esta tarea. El frontend los reemplaza al cargar el catalogo
  (`select` de `useVariableCatalog`), asi que el selector, el grafico, el
  panel del nucleo, el valor instantaneo, los `aria-label` y el PNG reciben
  el nombre ya traducido. Si una senal no tiene traduccion se usa la de
  espanol, y si tampoco, la del backend.
- **Terminologia.** Ingles tecnico, como en los documentos del OIEA
  ("Startup Log Channel 1", "Power Range Log Channel 1", "Control Rod 1
  Position"); portugues de Brasil con la misma logica.
- **Busqueda.** El selector encuentra una senal por el nombre traducido,
  por el nombre en espanol, por el id y por el grupo, sin importar
  mayusculas ni tildes.
- **Unidades.** No se traducen. El catalogo pasa a usar los simbolos
  `°C` y `µSv/h` en lugar de `C` y `uSv/h`.
