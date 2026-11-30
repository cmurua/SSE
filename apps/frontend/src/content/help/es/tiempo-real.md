# Tiempo real

La pantalla **Tiempo Real** muestra las variables del reactor en vivo durante
una operación. Solo está disponible con el reactor en modo OPERACIÓN
(`SERMO · ON`); en cualquier otro estado muestra un aviso (ver "Fin de la
operación", más abajo).

![Pantalla de Tiempo Real con dos variables elegidas](../img/tiempo-real-pantalla.png)

La pantalla tiene, de arriba hacia abajo:

- a la izquierda, el **selector de variables**;
- a la derecha, la **franja de la operación**, el **panel del núcleo**, los
  controles del gráfico, el **gráfico** y el **valor instantáneo** de cada
  variable elegida.

## Franja de la operación

Arriba del gráfico se ven los datos de la operación en curso: su
identificador (`Operación`), la hora de `Inicio`, la `Duración` y la hora de
la `Última muestra` recibida.

La casilla `Datos` indica si lo que se ve está al día:

- **En vivo**: llegan muestras normalmente.
- **Desactualizados**: pasaron más de 5 segundos sin muestras nuevas. Debajo
  se indica hace cuánto llegó la última.
- **Conectando...**: el sistema se está conectando (o reconectando) con el
  servidor. Reintenta solo.
- **Esperando datos...**: hay conexión, pero todavía no llegó ninguna
  muestra.
- **Sin variables**: no hay ninguna variable elegida.

## Selección de variables

El selector muestra las **34 variables** del reactor, agrupadas por
subsistema (canales de arranque y de marcha, protección, monitores de área,
circuito de moderador, barras de control y supervisión de operación). De cada
variable se ve su nombre, su identificador y su rango; las que son una
**consigna** (un umbral fijo, no una medición) lo indican.

- Haga clic en una variable para elegirla, y otra vez para quitarla.
- Con `Buscar variable...` se filtra la lista por nombre, identificador o
  grupo.
- Se pueden graficar **hasta 2 variables a la vez**. Al llegar a 2, las
  demás quedan deshabilitadas: quite una para elegir otra.
- Las elegidas aparecen arriba, en `Seleccionadas`, marcadas **A** y **B**
  con su color en el gráfico. La **×** al lado de cada una la quita.

Al entrar a la pantalla ya está elegida la `Potencia`.

## Modos del gráfico

Arriba del gráfico se elige el modo:

- **`Variable vs. tiempo`**: la evolución de cada variable en el tiempo. El
  gráfico muestra los **últimos 5 minutos** y avanza con cada muestra (el
  reactor envía una por segundo). Con dos variables, cada una tiene su propio
  eje vertical: la A a la izquierda y la B a la derecha.
- **`Variable vs. variable`**: una variable en función de la otra, la A en el
  eje horizontal (X) y la B en el vertical (Y). Por ejemplo, la potencia en
  función de la posición de una barra de control. Requiere 2 variables: con
  una sola, la opción está deshabilitada.

![Gráfico en modo variable vs. variable](../img/tiempo-real-xy.png)

El gráfico se arma con las muestras que llegan **desde que se abre la
pantalla** (o desde que se elige la variable): al principio está casi vacío
y se va completando hasta cubrir los 5 minutos. Lo ocurrido antes no se
muestra; para ver la operación desde su inicio, ábrala en Históricos cuando
termine.

Cambiar de modo no interrumpe la recepción de datos. Si estaba en
`Variable vs. variable` y quita una variable, el gráfico pasa a
`Variable vs. tiempo`; al elegir otra, vuelve solo al modo anterior.

## Valor instantáneo

Debajo del gráfico hay una tarjeta por cada variable elegida, con:

- su **valor instantáneo**: el de la última muestra recibida, con su unidad;
- el **mínimo**, el **promedio** y el **máximo** de los últimos 5 minutos.

Si en la última muestra una variable no trajo dato, se muestra el valor
anterior y se aclara que no es de la última muestra.

## Panel del núcleo

El panel **Núcleo del reactor** muestra, en todo momento y sin necesidad de
elegirlas, la posición de las **4 barras de control** y el **nivel de
moderador** en el núcleo:

![Panel del núcleo con las barras de control y el nivel de moderador](../img/tiempo-real-panel-nucleo.png)

- Cada barra es un canal vertical que se llena según su posición, de 0 %
  (abajo) a 100 % (arriba), con el valor en número. El color cambia según
  la posición. Una barra gris no tiene dato en la última muestra.
- El tanque muestra el nivel de moderador, en %, con su estado: **Nominal**
  (95 % o más), **Bajo** (entre 80 % y 95 %) o **Crítico** (menos de 80 %).

## Exportar el gráfico

El botón `Exportar PNG` descarga una imagen del gráfico tal como se ve en ese
momento. La imagen lleva el identificador de la operación, las variables y
los 5 minutos que muestra. El nombre del archivo también los incluye, por
ejemplo:

`SSE_OP-2025-001_POTM4-POSBC1_00h10m00s-00h15m00s.png`

donde los tiempos se miden desde el inicio de la operación. El botón está
deshabilitado mientras el gráfico no tiene datos.

En Tiempo Real solo se exporta la imagen. Para obtener los datos en una
planilla, abra la operación en Históricos una vez terminada.

## Fin de la operación

Cuando la operación termina (el reactor sale del modo OPERACIÓN o se produce
un SCRAM), la pantalla deja de actualizarse y muestra **"Tiempo Real no
disponible"**, sin necesidad de recargar. La operación queda guardada y
aparece enseguida en Históricos; el botón `Ir a Históricos` lleva al listado.

<!-- PENDIENTE 6.5: sumar la captura del aviso "Tiempo Real no disponible",
     sacada con el reactor detenido (`fpga.py stop`):
     img/tiempo-real-no-disponible.png (texto alternativo: Aviso de Tiempo Real no disponible con el reactor detenido) -->

Si el reactor vuelve a operar, la pantalla se habilita sola con la nueva
operación y conserva las variables que tenía elegidas. El gráfico empieza de
cero.

Si el sistema pierde la conexión (`SERMO · --` — SIN CONEXIÓN), la pantalla
muestra **"No se puede confirmar el estado del reactor"**, con la causa. Esto
no significa que la operación haya terminado: el sistema reintenta solo y
vuelve a mostrar los datos cuando se recupera la conexión.
