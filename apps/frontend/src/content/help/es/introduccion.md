<!-- Notas para quien edita: los pendientes de esta sección están marcados
     con "PENDIENTE 6.5" (ver docs/manual-usuario/README.md, "Pendiente"). -->

# Introducción

El Sistema de Soporte a la Enseñanza (SSE) muestra las variables operativas
del reactor nuclear de investigación RA-0 de la Universidad Nacional de
Córdoba. Está pensado para que estudiantes y docentes sigan en vivo las
prácticas y experimentos del reactor y consulten después las operaciones
pasadas.

Desde el menú superior se accede a las secciones del sistema:

- **Tiempo Real**: las variables del reactor en vivo, mientras hay una
  operación en curso.
- **Históricos**: las operaciones terminadas, para recorrerlas y exportar sus
  datos.
- **Ayuda**: este instructivo.
- **Conozca el RA-0**: información general del reactor.

El logo `SSE` lleva a la pantalla de Inicio, y el ícono **?** a esta Ayuda.

## Carácter del sistema

El SSE es un sistema de **solo lectura**: muestra lo que miden los
instrumentos del reactor, pero no permite controlarlo ni modificar ningún
dato. Nada de lo que se haga en el sistema tiene efecto sobre la planta.

## Ingreso

<!-- PENDIENTE 6.5 (depende de la Milestone 1, CAS). Esta sección describe el
     ingreso definido en las tareas 1.12 y 1.13, que todavía no está
     implementado: hoy el login es el simulado del prototipo y "Cerrar sesión"
     no cierra la sesión en CAS. Cuando se cierre la Milestone 1:
     - verificar el texto del botón `Ingresar con cuenta UNC` y los tres
       mensajes de error contra locales/es/auth.json;
     - verificar que "Cerrar sesión" también cierra la sesión en CAS;
     - sumar la captura de la pantalla de ingreso:
       img/introduccion-login.png (texto alternativo: Pantalla de ingreso con el botón Ingresar con cuenta UNC) -->

Para ingresar se usa la **cuenta de la UNC**, la misma de los demás sistemas
de la Universidad. No hace falta crear un usuario aparte.

1. En la pantalla de ingreso, presione `Ingresar con cuenta UNC`.
2. El navegador pasa al Autenticador de la UNC. Ingrese ahí su usuario y su
   contraseña.
3. Al validarse, vuelve al SSE, a la pantalla que quería abrir.

Si ya había ingresado a otro sistema de la UNC en el mismo navegador, el
Autenticador puede no pedir la contraseña otra vez.

El SSE nunca recibe ni guarda su contraseña: se ingresa siempre en el
Autenticador de la UNC. Por eso, si la olvidó o necesita cambiarla, tiene que
hacerlo por los canales de la UNC, no en el SSE.

Si el ingreso no se completa, la pantalla de ingreso muestra el motivo:

- **No se pudo completar el ingreso**: vuelva a intentarlo.
- **El Autenticador de la UNC no está disponible**: el problema es del
  Autenticador. Espere unos minutos y vuelva a intentarlo.
- **Se cerró la sesión**: la sesión venció. Ingrese nuevamente.

Para salir, use `Cerrar sesión` en el menú superior. Se cierra también la
sesión en el Autenticador de la UNC, así que el próximo ingreso vuelve a
pedir usuario y contraseña. Si usa una computadora compartida, cierre siempre
la sesión al terminar.

## Cierre de sesión por inactividad

<!-- PENDIENTE 6.5 (depende de la Milestone 4, inactividad). Esta sección
     describe lo definido en las tareas 4.1 a 4.4 (ADR 0007), que todavía no
     está implementado. Cuando se cierre la Milestone 4:
     - verificar los tiempos (5 min, aviso a los 4 min, cuenta de 60 s), qué
       cuenta como actividad y los textos `Seguir conectado`,
       `Cerrar sesión ahora` y "Su sesión se cerró por inactividad";
     - sumar la captura del aviso:
       img/introduccion-aviso-inactividad.png (texto alternativo: Aviso de cierre por inactividad con la cuenta regresiva) -->

Si pasan **5 minutos sin actividad**, el sistema cierra la sesión por su
cuenta. Cuenta como actividad usar el sistema: mover el mouse, hacer clic,
escribir, desplazarse por la pantalla o tocarla en un celular o tableta.

**Mirar Tiempo Real en vivo también cuenta como actividad**, aunque no toque
nada: mientras esté en Tiempo Real, con la pestaña a la vista y llegando
datos de una operación en curso, la sesión no se cierra. Así se puede seguir
una práctica completa sin tener que mover el mouse.

No cuentan como actividad:

- Una pestaña del SSE que no está a la vista (detrás de otra pestaña o con
  la ventana minimizada), aunque sea la de Tiempo Real.
- Dejar abierta cualquier otra pantalla sin usarla, por ejemplo Inicio o la
  Ayuda.
- La reproducción de una operación histórica: no es en vivo.

**Aviso previo.** A los 4 minutos sin actividad aparece un aviso con una
cuenta regresiva de 60 segundos y dos opciones:

- `Seguir conectado`: la sesión sigue abierta y la cuenta vuelve a empezar.
- `Cerrar sesión ahora`: cierra la sesión en el momento.

Si nadie responde, al terminar la cuenta se cierra la sesión, también en el
Autenticador de la UNC, y se vuelve a la pantalla de ingreso con el mensaje
"Su sesión se cerró por inactividad".

Si tiene el SSE abierto en varias pestañas, la actividad en cualquiera de
ellas mantiene la sesión en todas, y el aviso aparece y se cierra en todas a
la vez.

El servidor controla la inactividad por su lado. Si la computadora se
suspende o se cierra el navegador, al volver pasados los 5 minutos hay que
ingresar de nuevo.

## Estado del reactor

El indicador de la barra superior muestra en todo momento, en cualquier
pantalla, si el reactor está en operación:

![Barra superior con el indicador del estado del reactor en operación](../img/introduccion-estado-reactor.png)

- **EN OPERACIÓN** (punto verde que late): hay una operación en curso.
  Tiempo Real muestra los datos en vivo.
- **DETENIDO** (punto gris que late): el reactor no está en operación.
  Tiempo Real no está disponible; las operaciones anteriores se consultan en
  Históricos.
- **SIN CONEXIÓN** (punto ámbar quieto): el sistema no sabe en qué estado
  está el reactor. Puede ser porque se perdió la conexión con el servidor o
  porque el servidor dejó de recibir la señal del reactor; al pasar el mouse
  sobre el indicador se ve cuál de las dos. **No significa que el reactor
  esté detenido.** El sistema reintenta solo y el indicador se actualiza en
  cuanto vuelve la señal.
- **CONECTANDO** (punto gris quieto): el sistema está consultando el estado
  del reactor. Aparece unos instantes al abrir el SSE.

El indicador se actualiza solo, sin recargar la página. El punto late cuando
la señal está al día; si queda quieto, no hay datos del reactor. El estado
sale de SERMO, la señal con la que el reactor avisa que está en modo
OPERACIÓN (ver el Glosario).

## Idioma

El SSE está en español, inglés y portugués. Para cambiar de idioma, use el
botón con la bandera, a la derecha del indicador del reactor: el cambio se
aplica en el momento, sin recargar la página, y se recuerda para la próxima
vez.
