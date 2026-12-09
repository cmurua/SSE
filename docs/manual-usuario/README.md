# Manual de usuario (RF07)

RF07 pide que el SSE provea un Manual de Usuarios. Se entrega de dos formas,
**a partir del mismo contenido**:

- la pantalla de Ayuda del frontend (`/help`);
- un manual en PDF generado con pandoc (ver "Manual en PDF", mas abajo).

El instructivo debe cubrir, como minimo: login, tiempo real (incluyendo el
comportamiento cuando SERMO=false), consulta de historicos y exportacion.

## Donde vive el contenido

```
apps/frontend/src/content/help/
├── es/
│   ├── introduccion.md
│   ├── tiempo-real.md
│   ├── historicos.md
│   └── glosario.md
├── en/            (mismos nombres de archivo, tarea 7.5)
├── pt/            (mismos nombres de archivo, tarea 7.5)
└── img/           (imagenes, compartidas por todos los idiomas)
```

**Un archivo por seccion y por idioma.** El nombre del archivo es el id de la
seccion y es el mismo en todos los idiomas: la version en ingles de
`es/glosario.md` es `en/glosario.md`. El id tambien es la ruta de la
seccion en la pantalla de Ayuda (`/help/glosario`), que sirve para enlazarla
desde otras pantallas con `helpPath("glosario")`
(`apps/frontend/src/features/help/services/helpRoutes.ts`). `/help` y una
seccion inexistente llevan a la Introduccion.

| Id             | Seccion      |
|----------------|--------------|
| `introduccion` | Introduccion |
| `tiempo-real`  | Tiempo real  |
| `historicos`   | Historicos   |
| `glosario`     | Glosario     |

La seccion "Reportar / Sugerencias" del prototipo no se incluye: RF08 quedo
fuera de alcance (tarea 6.1).

El contenido es estatico: Vite lo empaqueta al compilar el frontend y no hay
endpoint en el backend (el stub `GET /help/sections` se elimino en la tarea
6.2). Para ver un cambio alcanza con guardar el archivo con el servidor de
desarrollo corriendo.

## Como se escribe una seccion

- **Markdown estandar (CommonMark).** No hay tablas ni otras extensiones de
  GitHub (si alguna vez hacen falta, se agrega `remark-gfm`).
- **Sin HTML.** La pantalla descarta el HTML incrustado. La unica excepcion
  util son los comentarios `<!-- ... -->`: sirven para dejar notas a quien
  edita y no aparecen ni en pantalla ni en el PDF.
- **Un solo titulo de nivel 1 (`#`), al principio**, con el nombre de la
  seccion en el idioma del archivo. En la pantalla de Ayuda es el nombre de la
  pestana (y no se repite en el panel); al unir las secciones en el PDF, cada
  `#` pasa a ser un capitulo.
- **Subtitulos con `##`** (y `###` si hace falta un nivel mas). No numerarlos
  a mano.
- **Glosario:** un termino por subtitulo `##`, seguido de su definicion en un
  parrafo. Con esa estructura la pantalla de Ayuda arma las dos columnas del
  mock: cada `##` con lo que le sigue hasta el proximo `##` es un bloque.
- Nombres de botones o de variables tal como aparecen en pantalla, entre
  comillas invertidas: `` `Exportar PNG` ``, `` `SERMO` ``.

Ejemplo:

```markdown
# Historicos

## Filtros de busqueda

Puede consultar operaciones pasadas combinando un rango de fechas y ...

![Filtros del listado de operaciones](../img/historicos-filtros.png)
```

## Imagenes

- Van en `src/content/help/img/` (png, jpg, gif, svg o webp).
- Se referencian **relativas al `.md`**, siempre con `../`:
  `![texto alternativo](../img/archivo.png)`. Asi la misma ruta funciona en
  pandoc y en la vista previa de GitHub; la pantalla de Ayuda la traduce a la
  URL que genera Vite. No se usan imagenes externas (URLs `https://...`).
- Nombre en minusculas con guiones, empezando por el id de la seccion:
  `tiempo-real-selector-variables.png`.
- Las imagenes son compartidas por todos los idiomas. Si una captura muestra
  texto que cambia con el idioma, la version traducida lleva el idioma como
  sufijo: `historicos-filtros-en.png`.
- Siempre con texto alternativo.

## Idiomas

El espanol (`es/`) es el idioma de referencia y tiene que estar completo. Si
una seccion no existe en el idioma activo, la pantalla muestra la version en
espanol. Para agregar un idioma alcanza con crear su carpeta con los mismos
nombres de archivo.

`en/` y `pt/` son traducciones de `es/` (tarea 7.5): **un cambio del
instructivo se hace primero en espanol y despues se lleva a los otros dos
idiomas**, en el mismo commit. Los nombres de botones y pantallas que se
citan entre comillas invertidas tienen que ser los de la interfaz en ese
idioma (`locales/<idioma>/*.json`). Cada traduccion usa sus propias
capturas, con el sufijo del idioma (`tiempo-real-pantalla-en.png`).

## Controles automaticos

`apps/frontend/src/features/help/services/helpContent.test.ts` falla si:

- falta alguna de las cuatro secciones en espanol;
- hay un archivo cuyo nombre no es un id de seccion conocido;
- un archivo no empieza con su titulo `#` o tiene mas de uno;
- una imagen referenciada no existe en `img/`.

Para agregar una seccion nueva hay que crear el archivo y sumar su id a
`HELP_SECTIONS` en `apps/frontend/src/features/help/services/helpContent.ts`.

## Manual en PDF

El PDF se genera con un solo comando, desde cualquier carpeta del repo:

```bash
scripts/docs/build_manual.sh        # los tres idiomas
scripts/docs/build_manual.sh en     # solo uno
```

Solo hace falta Docker: pandoc corre en un contenedor
(`infra/docker/manual.Dockerfile`, que suma a `pandoc/latex` las fuentes
DejaVu y el espanol y el portugues de LaTeX). La primera vez construye la
imagen `sse-manual`; despues tarda unos segundos por idioma.

- Genera un PDF por idioma, con las secciones de `<idioma>/` en el orden de
  las pestanas de la Ayuda, que lee de `HELP_SECTIONS` en `helpContent.ts`:
  una seccion nueva entra sola.
- Cada `#` es un capitulo y cada `##` una seccion numerada. Lleva portada,
  indice y la fecha de version en el idioma del manual. La fecha es la del
  ultimo commit que toco `src/content/help/<idioma>/` o
  `src/content/help/img/` (regenerar sin cambios da la misma fecha).
- Las imagenes salen con su texto alternativo como epigrafe ("Figura 2.1:
  ..."). Los comentarios `<!-- -->` no aparecen.
- Deja los archivos en
  `apps/frontend/public/manual/manual-usuario-sse-<idioma>.pdf`, que se
  versionan en el repo. La pantalla de Ayuda ofrece el del idioma activo con
  el boton "Descargar manual (PDF)", y un test verifica que existan los tres.

**Cuando regenerarlo:** en el mismo commit que cambie el contenido del
instructivo (un `.md` o una imagen de `img/`), y siempre antes de cada
version que se entregue. Asi el PDF que se descarga coincide con lo que
muestra la pantalla de Ayuda.

## Capturas de pantalla

Las capturas de `img/` no se sacan a mano: las saca un script que recorre el
SSE en un Firefox sin ventana, como lo haria un usuario.

```bash
scripts/docs/capture_help_screenshots.py                          # en espanol
scripts/docs/capture_help_screenshots.py --lang en --lang pt      # con sufijo -en y -pt
```

- Necesita el stack de desarrollo levantado (`scripts/dev/up.sh`) y
  Firefox con geckodriver (en Ubuntu, el snap de Firefox trae los dos).
  Ingresa al SSE con el CAS simulado, como el usuario de prueba `mgonzalez`
  (otro con `--user`).
- Usa el simulador de la FPGA: arranca una operacion si no habia, espera a
  que el grafico tenga datos (75 s, `--chart-seconds`) y al final la detiene
  para "Tiempo Real no disponible". Si habia una abierta, arranca otra al
  terminar.
- Para encontrar cada parte de la pantalla usa atributos `data-panel`,
  `data-mode`, `data-variable`, `data-window`, `data-scroll-thumb` y
  `data-live-toggle` de los componentes, que no cambian con el idioma ni con
  el estilo.
- Tarda alrededor de un minuto y medio por idioma. Despues de cambiar la interfaz,
  volver a correrlo y regenerar el PDF.

Para sumar una captura: agregarla a `capture()` en el script, con el nombre
que va a usar el `.md`.

## Pendiente

- Tarea 6.5: el contenido en espanol ya describe el sistema real, con
  capturas. Lo que falta esta anotado en los `.md` con comentarios que
  empiezan con `PENDIENTE 6.5`, en el lugar donde va cada cosa
  (`grep -rn "PENDIENTE 6.5" apps/frontend/src/content/help`):
  - `introduccion.md`, "Ingreso": verificar contra la Milestone 1 (CAS) y
    sumar la captura de la pantalla de ingreso;
  - `introduccion.md`, "Cierre de sesion por inactividad": verificar contra
    la Milestone 4 y sumar la captura del aviso;
  - `glosario.md`: revision del personal del RA-0.

  Cada captura pendiente tiene en su comentario el nombre de archivo y el
  texto alternativo. Al tener la imagen, se agrega fuera del comentario como
  `![texto alternativo](../img/archivo.png)`. Dentro de un comentario no se
  puede escribir con esa sintaxis: el test de `helpContent` exigiria que la
  imagen ya exista.
