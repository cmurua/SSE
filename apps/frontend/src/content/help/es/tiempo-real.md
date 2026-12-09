# Tiempo real

La pantalla **Tiempo Real** muestra las variables del reactor en vivo durante
una operación. Solo está disponible con el reactor en operación (indicador
**EN OPERACIÓN**); en cualquier otro estado muestra un aviso (ver "Fin de la
operación", más abajo).

![Pantalla de Tiempo Real con dos variables elegidas](../img/tiempo-real-pantalla.png)

La pantalla tiene, de arriba hacia abajo:

- a la izquierda, el **selector de variables**;
- a la derecha, la **franja de la operación**, el **panel del núcleo**, los
  controles del gráfico, el **gráfico**, la **barra de desplazamiento** y el
  **valor instantáneo** de cada variable elegida.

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
  gráfico muestra los últimos minutos o segundos, según la ventana elegida
  (ver "Ventana y desplazamiento", más abajo), y avanza con cada muestra (el
  reactor envía una por segundo). Con dos variables, cada una tiene su propio
  eje vertical: la A a la izquierda y la B a la derecha.
- **`Variable vs. variable`**: una variable en función de la otra, la A en el
  eje horizontal (X) y la B en el vertical (Y). Por ejemplo, la potencia en
  función de la posición de una barra de control. Requiere 2 variables: con
  una sola, la opción está deshabilitada.

![Gráfico en modo variable vs. variable](../img/tiempo-real-xy.png)

El gráfico se arma con las muestras que llegan **desde que se abre la
pantalla** (o desde que se elige la variable): al principio está casi vacío
y se va completando hasta cubrir la ventana elegida. El sistema guarda los
**últimos 5 minutos**; lo ocurrido antes no se muestra. Para ver la
operación desde su inicio, ábrala en Históricos cuando termine.

Cambiar de modo no interrumpe la recepción de datos. Si estaba en
`Variable vs. variable` y quita una variable, el gráfico pasa a
`Variable vs. tiempo`; al elegir otra, vuelve solo al modo anterior.

## Ventana y desplazamiento

### Ventana visible

Al lado del modo, `Últimos` elige cuánto tiempo muestra el gráfico:
**10 s**, **30 s**, **1 min**, **2 min** o **5 min**. Al entrar a la
pantalla son 5 minutos. Una ventana corta deja ver el detalle de los últimos
segundos; una larga, la tendencia.

La ventana se mantiene al cambiar de variables o de modo. En
`Variable vs. variable` se dibujan solo los pares de la ventana. El
mínimo, el promedio y el máximo del valor instantáneo siguen siendo de los
últimos 5 minutos, cualquiera sea la ventana.

### Barra de desplazamiento

Debajo del gráfico, la barra recorre los 5 minutos guardados de las
variables elegidas. A los costados se ve la hora de la muestra más vieja y
la de la más nueva, y la manija es la ventana que se está viendo.

- Arrastre la manija hacia la izquierda para ver un momento anterior, o haga
  clic en la barra para llevar la manija a ese lugar.
- Con el teclado, con la manija enfocada: ← y ↓ la llevan un décimo de la
  ventana hacia atrás, y → y ↑ hacia adelante; Av Pág retrocede una ventana
  entera y Re Pág avanza una; Inicio la lleva a lo más viejo y Fin vuelve al
  vivo.

Con la ventana de 5 minutos, o mientras lo guardado no supera la ventana
(en los primeros segundos), no hay nada para recorrer y la barra se ve
deshabilitada.

Al mover la barra hacia atrás, la vista se **detiene**: el gráfico queda
quieto aunque sigan llegando muestras, y el título dice hasta qué hora se
está viendo, por ejemplo `Viendo hasta 10:42:42`. La recepción no se
interrumpe: la franja de la operación, el panel del núcleo y el valor
instantáneo siguen mostrando lo último. Si el tramo que se ve deja de estar
guardado (porque pasaron 5 minutos), la vista se corre lo justo para seguir
dentro de lo guardado.

![Gráfico con la vista detenida, el título "Viendo hasta" y el control En vivo en gris](../img/tiempo-real-detenido.png)

Cambiar la ventana con la vista detenida conserva la hora hasta la que se
ve. Cambiar de modo también la conserva; cambiar de variables, en cambio,
vuelve al vivo, porque de las variables nuevas no hay nada guardado.

### Volver al vivo

A la derecha de la barra está el control **● En vivo**:

- con el punto **verde**, que late, el gráfico sigue lo nuevo;
- con el punto **gris**, la vista está detenida. Haga clic en él para
  volver al vivo con la misma ventana (al pasar el mouse dice
  `Volver al vivo`).

También se vuelve al vivo llevando la manija al extremo derecho, o con Fin.

Este control indica si el **gráfico** sigue lo nuevo. No hay que
confundirlo con el `En vivo` de la casilla `Datos` de la franja de la
operación, que indica si **llegan muestras**: con la vista detenida, los
datos siguen llegando y la franja sigue diciendo `En vivo`.

## Marcar un punto

Para leer el valor exacto de un punto, haga clic sobre el gráfico: se marca
la muestra más cercana al clic, de cualquiera de las dos curvas, con un
círculo y una etiqueta que dice:

- en `Variable vs. tiempo`: la variable, la hora de la muestra y su valor
  con la unidad. Una línea vertical marca el instante;
- en `Variable vs. variable`: "B en función de A", el valor de cada una y
  la hora.

![Gráfico con un punto marcado y su etiqueta](../img/tiempo-real-punto.png)

- Un clic en otro lugar mueve el punto; un clic sobre el punto, o Esc, lo
  borra.
- Con el gráfico enfocado (después de un clic, o con Tab), las flechas
  ← y → pasan a la muestra anterior o siguiente de la misma curva. Sin
  punto marcado, ← marca la última muestra y → la primera.

Marcar un punto no detiene el gráfico: el punto queda sobre su muestra y se
corre con el vivo. Se borra cuando sale de la ventana que se ve y al cambiar
de variables, de modo o de operación. Para estudiar un momento con calma,
detenga primero la vista con la barra de desplazamiento.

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
el tramo que muestra: la ventana elegida o, con la vista detenida, el tramo
que se está viendo. Si hay un punto marcado, la imagen lo incluye con su
etiqueta. El nombre del archivo también indica la operación, las variables
y el tramo, por ejemplo:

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

![Aviso de Tiempo Real no disponible con el reactor detenido](../img/tiempo-real-no-disponible.png)

Si el reactor vuelve a operar, la pantalla se habilita sola con la nueva
operación y conserva las variables que tenía elegidas. El gráfico empieza de
cero.

Si el sistema pierde la conexión (indicador **SIN CONEXIÓN**), la pantalla
muestra **"No se puede confirmar el estado del reactor"**, con la causa. Esto
no significa que la operación haya terminado: el sistema reintenta solo y
vuelve a mostrar los datos cuando se recupera la conexión.
