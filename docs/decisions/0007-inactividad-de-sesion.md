# ADR 0007 — Cierre de sesion por inactividad

## Estado
Aceptado. Cierra la tarea 4.1 y es la base de las tareas 4.2 a 4.4
(Milestone 4).

Se monta sobre la sesion de servidor del ADR 0003 (Milestone 1): tabla
`user_sessions` con `last_seen_at`, cookie `sse_session` y sin tokens. Cambia
dos cosas de ese ADR: el default de `SESSION_IDLE_MINUTES` (de 60 a 5) y que
actualiza `last_seen_at`.

## Contexto
Las PCs del laboratorio son compartidas. Una sesion que queda abierta cuando
la persona se va la puede usar la siguiente, y con ella la sesion de CAS.

La Milestone 1 ya vence las sesiones por inactividad, pero con una regla
pensada como provisoria:

- `AuthService.resolve()` actualiza `last_seen_at` en cada request REST (como
  mucho una vez por minuto, `TOUCH_INTERVAL`).
- El limite es `SESSION_IDLE_MINUTES`, con default 60.
- Un WebSocket abierto no extiende la sesion. Su vigilante (tarea 1.9) la
  corta con `1008` cuando vence.

Esa regla mide requests, no personas. El SPA hace requests solo (al cargar
una pantalla, al reintentar, al refrescar datos), asi que una pestana abierta
sin nadie delante puede mantener viva la sesion. Y al reves: quien mira
Tiempo Real durante una practica, sin tocar nada, no hace requests REST, y
la sesion se le cerraria en medio de la operacion.

Decisiones del equipo que este ADR toma como dadas:

- **D1**: mirar un grafico en vivo cuenta como actividad. Una practica
  completa se puede seguir en Tiempo Real sin mover el mouse.
- **D2**: el cierre por inactividad es el mismo logout de la Milestone 1:
  cierra tambien la sesion de CAS. Si no, en una PC compartida el proximo
  ingreso entraria sin pedir la contrasena.

## Decision

### Tiempo de inactividad
- **5 minutos**, configurable con `SESSION_IDLE_MINUTES` en el backend (la
  variable de la tarea 1.4). El default pasa de 60 a 5 en la tarea 4.2.
- Minimo **2 minutos**: el aviso aparece 60 s antes del cierre (ver abajo) y
  tiene que quedar al menos un minuto sin aviso. Settings rechaza un valor
  menor al arrancar.
- El frontend no tiene el valor fijo en el codigo: lo recibe en
  `GET /auth/me`, en `idle_timeout_seconds`.
- La vida maxima (`SESSION_MAX_HOURS`, 12 h) no cambia. La actividad no la
  extiende: pasadas 12 h la sesion vence aunque se este usando, y ese cierre
  es el vencimiento comun, no uno por inactividad.

### Que cuenta como actividad
- **La interaccion del usuario** con la pagina: `pointerdown`,
  `pointermove`, `keydown`, `wheel`, `scroll` y `touchstart`.
- **Mirar un grafico en vivo (D1)**: estar en la pantalla de Tiempo Real con
  todo esto a la vez:
  - la pestana visible (`document.visibilityState === "visible"`);
  - una operacion en curso (pantalla en estado `available`);
  - muestras llegando (frescura `live`).

  Si falta cualquiera de las tres, no cuenta: con la operacion terminada o
  sin datos no hay nada en vivo que mirar.

### Que no cuenta
- Una **pestana oculta** (detras de otra o con la ventana minimizada),
  aunque este en Tiempo Real con datos llegando: nadie la esta mirando.
- Las **requests REST y los mensajes WebSocket automaticos**. Por eso, a
  partir de la tarea 4.2, **una request cualquiera deja de actualizar
  `last_seen_at`**: solo lo hace `POST /api/v1/auth/activity`, y desde ese
  momento el campo significa "ultima actividad del usuario". Se retira
  `TOUCH_INTERVAL` de `resolve()`.
- **Otras pantallas abiertas sin interaccion**: Inicio, historicos sin
  tocar, Ayuda.
- La **reproduccion de una operacion historica**: no es en vivo.

### Como se informa la actividad al servidor
El navegador lleva la cuenta con la hora real (`Date.now()`), no contando
ticks de un timer: el navegador frena los timers de las pestanas ocultas.
Recalcula al volver la pestana a la vista (`visibilitychange`). Una pestana
que vuelve despues del limite cierra en el acto.

El servidor solo se entera por `POST /api/v1/auth/activity`:

- Exige sesion y `X-Client-Ajax: 1` (CSRF, ADR 0003). Responde 204.
- El navegador lo manda **como mucho una vez por minuto**, con los dos
  bordes de la ventana:
  - **al empezar**: la primera actividad despues de un minuto sin envios se
    manda en el momento;
  - **al terminar**: si hubo actividad durante la ventana, se manda al
    cumplirse el minuto.

  Sin el envio del final, el servidor podria quedar hasta un minuto atras de
  la ultima actividad real. Ejemplo: actividad en el segundo 0 (se manda) y
  en el 59 (no se manda). El navegador cerraria a los 5:59, pero el servidor
  ya daria la sesion por inactiva a los 5:00, y un "Seguir conectado" a los
  5:30 recibiria un 418.
- La ventana de un minuto es **comun a todas las pestanas**: cada envio se
  avisa por el `BroadcastChannel` (ver "Varias pestanas") y las demas
  cuentan desde ahi.
- El servidor ignora, sin error, un aviso que llega a **menos de 30 s** del
  ultimo que guardo. Es un tope contra un cliente que lo mande en loop, no
  parte del ritmo normal. Es la mitad de la ventana del cliente a proposito:
  con el mismo valor de los dos lados, el envio del final quedaria justo en
  el limite y podria descartarse.
- **"Seguir conectado" manda la actividad en el momento**, sin esperar la
  ventana.

### Aviso previo
- **60 s antes del cierre** (con el default, a los 4 minutos sin actividad)
  aparece un dialogo con cuenta regresiva y dos opciones:
  - "Seguir conectado": cuenta como actividad y cierra el dialogo;
  - "Cerrar sesión ahora": hace el logout manual.
- Se define relativo al cierre, no como "a los 4 minutos", para que siga
  valiendo si cambia `SESSION_IDLE_MINUTES`.
- Mientras el dialogo esta abierto, **solo "Seguir conectado" cuenta como
  actividad**: mover el mouse o desplazarse no lo cierra. Si no, el
  movimiento que hace la persona para llegar al boton cerraria el aviso sin
  que lo lea.
- Es accesible: `role="alertdialog"` y el foco en "Seguir conectado".

### Varias pestanas
La actividad en cualquier pestana del SSE mantiene viva la sesion en todas.
Se sincronizan con `BroadcastChannel("sse-session")`, con tres mensajes:

- **actividad**: reinicia la cuenta en todas y marca el envio al servidor,
  si lo hubo;
- **aviso**: el dialogo aparece y se cierra en todas a la vez;
- **cierre**: la pestana que cierra la sesion lo avisa y las demas van
  directo a `/login?reason=idle`, sin volver a pasar por el logout. Si dos
  pestanas llegan a navegar al logout a la vez no pasa nada: es idempotente.

### Que hace el cierre (D2)
Es el mismo logout de la Milestone 1, con el motivo:

1. El navegador navega a `GET /api/v1/auth/logout?reason=idle`. `reason`
   es opcional y solo acepta `idle`; cualquier otro valor se ignora.
2. El backend borra la sesion, corta sus WebSocket, borra la cookie y
   redirige al `/logout` de CAS con
   `service={CAS_SERVICE_URL}/login?reason=idle`. Se cierra tambien la
   sesion de CAS.
3. CAS vuelve a `/login?reason=idle` y el SPA muestra "Su sesión se cerró
   por inactividad" (es, en y pt).

El navegador hace este mismo cierre cuando es el servidor el que dio la
sesion por inactiva (ver abajo): al volver de una suspension, por ejemplo.
La sesion del SSE ya no existe, pero la de CAS si, y hay que cerrarla igual.

### Del lado del servidor
El timer del navegador no alcanza. Si la persona cierra el navegador y lo
vuelve a abrir, o la PC se suspende, no hay JS corriendo que cierre nada.
Con una cookie sin vencimiento propio (`sse_session` no tiene `Max-Age`, y
los navegadores que restauran la sesion la conservan), la cookie seguiria
sirviendo si el servidor no controlara la inactividad.

- `resolve()` rechaza una sesion con `now - last_seen_at` mayor que
  `SESSION_IDLE_MINUTES`. La borra, lo registra en la auditoria y lanza
  `SessionIdleError` (un caso de `SessionRequiredError`):
  - **REST** responde **418** con el cuerpo
    `{"detail": "...", "code": "session_idle"}`. El resto de los 418 (sin
    cookie, sesion inexistente, vencimiento absoluto) llevan
    `"code": "session_required"`. El SPA decide por `code`, no por
    `detail`, que es texto para humanos.
  - **WebSocket** cierra con **1008** y motivo `session_idle`, en el
    handshake y desde el vigilante con la conexion abierta. Es el unico
    motivo de cierre que el cliente lee: el resto de los 1008 se siguen
    distinguiendo solo por el codigo.
- El **vigilante de los WebSocket** (tarea 1.9) ya duerme hasta
  `min(expires_at, last_seen_at + idle)` y vuelve a consultar. Ahora lo que
  corre ese vencimiento es `POST /auth/activity`, no cualquier request.
- **Auditoria** (tarea 1.10): el cierre por inactividad queda en
  `audit_logs` con `action = logout`, `detail = idle` y el usuario. Si lo
  detecta `resolve()`, la fila la escribe el. El logout que hace despues el
  navegador ya no encuentra la sesion y se registra como hoy un logout sin
  sesion (sin usuario), con `detail = idle`.

### Error aceptado
Con dos pestanas que mandan la actividad casi a la vez, el servidor puede
descartar la segunda (menos de 30 s, ver arriba) y quedar hasta 30 s atras
de la ultima actividad real. En ese caso la sesion se cierra hasta 30 s
antes que la cuenta del navegador, con el aviso ya en pantalla: el 418 o el
1008 `session_idle` disparan el cierre normal. No se coordina un envio
unico entre pestanas por eso.

## Alternativas descartadas

**Solo el timer del navegador.** No cubre el navegador cerrado ni la PC
suspendida: al volver, la cookie seguiria valiendo. El servidor es el que
garantiza el limite; el navegador lo hace visible y avisa antes.

**Mantener "cualquier request extiende la sesion" (Milestone 1).** El SPA
hace requests solo, sin que nadie lo use, y una pestana abierta mantendria
la sesion indefinidamente (hasta las 12 h). Ademas no sirve para D1: mirar
Tiempo Real no hace requests REST.

**Contar los mensajes del WebSocket de Tiempo Real como actividad en el
servidor.** Llegan con la pestana oculta y con nadie delante. Para D1 hace
falta saber que la pestana esta visible, y eso solo lo sabe el navegador.

**Que el aviso se cierre con cualquier movimiento.** El movimiento para
llegar al boton lo cerraria sin que la persona lo lea.

**Sincronizar pestanas con eventos de `localStorage`.** Funciona, pero
obliga a escribir datos que no se quieren guardar. `BroadcastChannel` es el
mecanismo hecho para esto y lo tienen todos los navegadores que soporta el
SSE.

## Consecuencias

- `POST /api/v1/auth/activity` es lo unico que extiende una sesion. Un
  cliente que no es el SPA (un script con la sesion de desarrollo de
  `scripts/dev/dev_session.py`) la pierde a los 5 minutos si no lo llama.
  Los scripts de carga que duran mas tienen que llamarlo, o correr con un
  `SESSION_IDLE_MINUTES` mayor.
- El 418 lleva `code`. El SPA distingue el cierre por inactividad (ir al
  logout con `reason=idle`) del vencimiento comun (ir a
  `/login?error=session_expired`), en `notifySessionExpired()`.
- El mensaje en `/login` depende de que el `/logout` de CAS respete
  `service` y vuelva al SSE. Es la pregunta 3 a PSI del ADR 0003, todavia
  sin respuesta (tarea 1.15). Si no lo respeta, la sesion se cierra igual en
  el SSE y en CAS, pero la persona queda en la pagina de CAS y no ve el
  mensaje.
- Documentos que describen la regla vieja y se actualizan con este ADR:
  `docs/architecture/websocket-protocol.md`, la tabla de variables del
  ADR 0003 y `apps/backend/README.md`. El codigo y sus comentarios los
  cambia la tarea 4.2.
- Los documentos del contrato que hoy esta implementado se actualizan junto
  con el codigo: `docs/api/README.md` (`POST /auth/activity`,
  `idle_timeout_seconds`, `reason=idle` y el `code` del 418) en la tarea
  4.2, y `apps/frontend/README.md` (el cierre por inactividad frente al
  vencimiento comun) en la tarea 4.3.
- El instructivo (`apps/frontend/src/content/help/es/introduccion.md`,
  "Cierre de sesion por inactividad") ya describe este comportamiento. Se
  verifica contra la implementacion al cerrar la Milestone 4 (tarea 6.5).
