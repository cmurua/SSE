# Históricos

En **Históricos** se consultan las operaciones pasadas del reactor: se pueden
recorrer muestra a muestra, reproducir como un video y exportar a imagen o a
planilla.

Solo aparecen las **operaciones terminadas**. La operación en curso se sigue
en Tiempo Real y entra al listado en cuanto termina.

## Listado de operaciones

![Listado de operaciones con el panel de criterios de búsqueda](../img/historicos-listado.png)

El listado muestra primero las operaciones más recientes, de a 20 por página.
De cada operación se ve:

- `ID`: su identificador, por ejemplo `OP-2025-001`;
- `Operación`: su nombre;
- `Fecha`: el día, la hora de inicio y la duración;
- `Operador`: quién la realizó;
- `Muestras`: cuántas muestras se registraron (una por segundo).

El botón `Ir a la operación` abre su detalle. Con las flechas y los números
de abajo se cambia de página.

## Criterios de búsqueda

En el panel `Criterios de búsqueda` se puede filtrar por:

- **`Desde` y `Hasta`**: el día en que empezó la operación. Los dos días se
  incluyen. Se puede completar solo uno: solo `Desde` muestra las
  operaciones a partir de ese día, y solo `Hasta`, las anteriores. `Desde`
  no puede ser posterior a `Hasta`, y ninguna de las dos puede ser
  posterior a hoy.
- **`ID o nombre`**: muestra las operaciones cuyo identificador o nombre
  contienen el texto escrito, sin distinguir mayúsculas de minúsculas. Por
  ejemplo, `2025` encuentra todas las del 2025.

Los filtros se aplican con `Aplicar filtros` (o con Enter) y se quitan con
`Limpiar`. Si no hay operaciones que coincidan, el listado lo indica.

Los filtros y la página quedan en la dirección de la página. Así, el botón
Atrás del navegador vuelve a la búsqueda anterior, y se puede guardar o
compartir el enlace de una búsqueda.

## Detalle de una operación

El detalle muestra arriba los datos de la operación: nombre, operador,
duración, cantidad de muestras y las notas que haya dejado el operador.
`Volver al listado` regresa al listado con los mismos filtros y en la misma
página.

![Detalle de una operación histórica](../img/historicos-detalle.png)

Debajo está el mismo visor que en Tiempo Real (ver la sección Tiempo real):

- el **selector de variables**, con hasta 2 variables a la vez;
- los modos **`Variable vs. tiempo`** y **`Variable vs. variable`**;
- el **panel del núcleo**, con las barras de control y el nivel de
  moderador;
- el **valor instantáneo** de cada variable elegida;
- el **punto marcado**, para leer el valor de una muestra (ver "Marcar un
  punto", más abajo).

La ventana visible y la barra de desplazamiento son solo de Tiempo Real:
acá el tramo que se ve es la ventana de análisis.

La diferencia es que acá el panel del núcleo y los valores instantáneos
muestran el instante en que está el **cursor** de la reproducción, y el
mínimo, el promedio y el máximo se calculan sobre toda la ventana de
análisis.

Al abrir una operación, la ventana de análisis es la operación entera y el
cursor está al final: se ve la operación completa.

## Ventana de análisis

La **ventana de análisis** es el tramo de la operación que se estudia. El
gráfico, las estadísticas y la exportación se refieren siempre a ella.

![Ventana de análisis y controles de reproducción](../img/historicos-ventana.png)

Para elegir el tramo:

- escriba el `Inicio (min)` y el `Fin (min)`, en minutos desde el inicio de
  la operación (admiten decimales, para operaciones cortas). Lo escrito se aplica
  al salir del campo o con Enter; Escape lo descarta;
- o arrastre las dos manijas de la barra `Rango`. También se mueven con las
  flechas del teclado.

En el encabezado del recuadro se resume la ventana elegida: desde y hasta
qué minuto va, cuánto dura y cuántas muestras tiene.

En ventanas largas (más de unas 2000 muestras), el gráfico muestra
**promedios** de varios segundos en lugar de cada muestra, para que se
dibuje rápido. Las estadísticas lo indican ("sobre promedios de N s"). Al
achicar la ventana se vuelve a ver cada muestra. La exportación de la tabla
siempre incluye todas las muestras.

## Reproducción

La operación se puede reproducir **como un video**: el gráfico se va
dibujando desde el inicio de la ventana hasta el cursor, y el panel del núcleo
y los valores instantáneos acompañan al cursor.

- **Reproducir / Pausar** (el botón redondo ▶): arranca o detiene la
  reproducción. Si el cursor está al final de la ventana, arranca desde el
  principio.
- `Reiniciar`: lleva el cursor al inicio de la ventana, en pausa.
- **Velocidad**: cuántos segundos de la operación pasan por cada segundo
  real. Las opciones son **1×** (tiempo real), **10×**, **60×** (un minuto
  de operación por segundo, la velocidad inicial) y **600×** (diez minutos
  por segundo).
- **Barra del cursor**: arrástrela para ir a un instante cualquiera, aun
  durante la reproducción. Al lado se ve la posición del cursor.

La reproducción se detiene al llegar al final de la ventana.

## Marcar un punto

Como en Tiempo Real, un clic sobre el gráfico marca la muestra más cercana
y muestra su valor en una etiqueta; otro clic lo mueve, y un clic sobre el
punto o Esc lo borra. Con el gráfico enfocado, las flechas ← y → pasan a la
muestra anterior o siguiente. La etiqueta y el uso del teclado se explican
en "Marcar un punto", en la sección Tiempo real.

En Históricos, además:

- el punto se borra al cambiar de variables o de modo, o si queda fuera de
  la ventana de análisis;
- si el gráfico muestra promedios (ventanas largas) y se mueve la ventana,
  el punto pasa a la muestra más cercana en lugar de perderse;
- durante la reproducción, un punto marcado más adelante que el cursor no se
  ve hasta que el cursor lo alcanza.

## Exportación

Arriba del gráfico hay dos botones:

- **`Exportar PNG`**: descarga una imagen del gráfico **tal como se ve**:
  desde el inicio de la ventana hasta el cursor. La imagen lleva la
  operación, las variables, la ventana y la posición del cursor. Si se ve
  un punto marcado, la imagen lo incluye con su etiqueta.
- **`Exportar tabla`**: descarga un archivo **CSV** con **todas las
  muestras de la ventana entera** (no solo hasta el cursor, y sin promediar),
  con las variables elegidas. Si no hay ninguna elegida, incluye las 34
  variables del reactor.

El nombre de los archivos indica la operación, las variables y la ventana, en
tiempo desde el inicio de la operación. Por ejemplo:

`SSE_OP-2025-001_LOGA1-POTM4_00h05m00s-01h30m00s.csv`

El CSV está preparado para abrirse con doble clic en una planilla en
español (Excel o LibreOffice Calc):

- las columnas van separadas por punto y coma (`;`) y los decimales usan
  coma;
- la primera fila tiene los nombres de las columnas: `timestamp` y una
  columna por variable con su unidad, por ejemplo `POTM4 [W]`;
- hay una fila por muestra (una por segundo);
- el `timestamp` está en formato ISO 8601 y en **hora UTC**, no en la hora
  de Argentina (UTC−3): `2025-03-14T13:05:00.000+00:00` corresponde a las
  10:05;
- si una variable no tiene dato en una muestra, la celda queda vacía (no es
  un cero).
