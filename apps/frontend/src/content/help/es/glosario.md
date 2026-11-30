<!-- Convención: un término por título `##`, seguido de su definición.

     PENDIENTE 6.5: revisión del personal del RA-0. Los términos del reactor
     (de SERMO a CIC / BF₃) salen del prototipo, con definiciones ajustadas, y
     no están validados. Pedir que revisen en particular:
     - SCRAM: si la detención es solo por las barras de seguridad o también
       por otro medio (por ejemplo, la descarga del moderador);
     - RA-0: el tipo de reactor ("tipo Argonauta" en el prototipo, que se
       quitó por no estar confirmado);
     - CIC / BF₃: qué detectores usa cada canal (arranque y marcha);
     - Moderador: si conviene nombrar el material.
     Los términos del sistema (Operación, Muestra, Consigna) describen el SSE
     y no necesitan esa revisión. Al terminar, borrar esta nota. -->

# Glosario

## SERMO

Señal binaria del reactor que indica si se encuentra en modo OPERACIÓN.
Mientras está activa, el SSE registra una operación y la muestra en Tiempo
Real.

## SCRAM

Detención rápida del reactor por inserción de las barras de control de
seguridad, ante una condición fuera de rango. Termina la operación en curso.

## RA-0

Reactor nuclear de investigación de la Universidad Nacional de Córdoba, en la
Facultad de Ciencias Exactas, Físicas y Naturales, utilizado con fines
didácticos y experimentales.

## Reactividad

Medida de cuánto se aparta el reactor del estado crítico. Es cero cuando el
reactor está crítico (potencia estable), positiva cuando la potencia crece y
negativa cuando disminuye. Se expresa habitualmente en pcm.

## pcm

"Por ciento mil": unidad de reactividad equivalente a 10⁻⁵.

## Período

Tiempo en que la potencia del reactor varía en un factor e (≈ 2,718) cuando
cambia en forma exponencial. Un período largo indica un cambio lento de
potencia, y un período infinito, potencia estable.

## Barras de control

Barras de material absorbente de neutrones cuya posición regula la
reactividad del reactor. En el SSE su posición se expresa en % de recorrido.

## Moderador

Medio que frena los neutrones para que puedan producir nuevas fisiones. El
SSE muestra su nivel en el núcleo en el panel del núcleo.

## CIC / BF₃

Cámaras de ionización compensadas (CIC) y detectores proporcionales de
trifluoruro de boro (BF₃), que componen la cadena de instrumentación
neutrónica.

## Operación

En el SSE, cada período en que SERMO está activo. Se registra completa, con
una muestra por segundo, y al terminar queda disponible en Históricos.

## Muestra

Conjunto de los valores de todas las variables del reactor en un mismo
instante. El SSE registra una por segundo.

## Consigna

Variable que no es una medición, sino un umbral configurado en el reactor,
por ejemplo un nivel de disparo de un monitor de área. Se mantiene constante
mientras no la cambie un operador.
