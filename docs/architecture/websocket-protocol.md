# Contrato de WebSocket

## Topicos

| Topico | Endpoint | Que publica |
|---|---|---|
| `reactor.state` | `/api/v1/reactor-state/ws` | Cambios de estado SERMO/operacion |
| `realtime.samples` | `/api/v1/realtime/ws` | Muestras nuevas, solo de las variables que elige el cliente, mientras el reactor opera |

El origen de `reactor.state` es la senal MQTT de la FPGA, no la base: ver
`docs/architecture/mqtt-protocol.md`. No confundir los topicos MQTT
(FPGA -> backend) con estos, que son backend -> navegador.

Ambos definidos en `apps/backend/app/websocket/events.py` (backend) y
deben reflejarse en `apps/frontend/src/services/websocket/topics.ts`
(frontend). Mantener ambos archivos sincronizados manualmente por ahora;
si el contrato crece, evaluar generarlo desde un esquema compartido
(ver "packages/" en la explicacion de la estructura).

`reactor.state` es de **solo bajada**: el servidor publica y el cliente
escucha; lo que mande el cliente se descarta. `realtime.samples` acepta un
unico mensaje del cliente, `subscribe`, para elegir que variables recibir
(ver abajo).

## Autenticacion

> **En transicion.** El ADR 0003 reemplaza al ADR 0005: el WebSocket va a
> autenticarse con la cookie de sesion `sse_session`, que el navegador manda
> solo en el handshake, y con el chequeo del header `Origin`. Desaparecen el
> token en la URL y el cierre `4401`: sin sesion, sesion vencida u origen
> ajeno cierran con `1008`. Esta seccion describe el mecanismo con JWT que
> todavia corre en el codigo; se reescribe en la tarea 1.9.

Todo WebSocket exige la misma sesion que REST: el **access token** JWT. El
porque de cada decision esta en `docs/decisions/0005-autenticacion-websocket.md`.

### Como viaja el token

Por **uno solo** de estos medios (RFC 6750):

| Medio | Para quien | Ejemplo |
|---|---|---|
| Query param `access_token` | Navegador (la API `WebSocket` no admite headers) | `new WebSocket(\`${base}/api/v1/reactor-state/ws?access_token=${token}\`)` |
| Header `Authorization: Bearer` | Clientes que pueden mandar headers (scripts, tests) | `Authorization: Bearer eyJ...` |

Mandarlo por los dos medios a la vez, o repetir el query param, se rechaza.
Un refresh token no sirve.

El token se valida **antes** de suscribir al cliente: una conexion rechazada
no recibe ningun dato, solo el cierre.

### Codigos de cierre

| Codigo | Significado | Que hace el cliente |
|---|---|---|
| `1008` | Falta el token, es invalido o es un refresh | No reintentar: volver al login |
| `4401` | El token vencio (en el handshake o con la conexion abierta) | Renovar con `POST /auth/refresh` y reconectar con el token nuevo |
| `1013` | El cliente no consumia los mensajes a tiempo | Reconectar con backoff |
| `4409` | Solo `realtime.samples`: el reactor no opera. Al conectarse con SERMO apagado, o al terminar la operacion | No reintentar en loop: esperar a que `reactor.state` informe `sermo: true` y reconectar |
| `1006` | Corte sin cierre (red, servidor caido) | Reconectar con backoff |

El motivo (`reason`) acompana al codigo como texto para humanos; el cliente
decide solo por el codigo. Definidos en `WSCloseCode`
(`app/websocket/events.py`) y `WS_CLOSE_CODES` (`topics.ts`).

**Vencimiento con la conexion abierta.** El servidor cierra con `4401` en el
instante en que vence el access token con el que se abrio la conexion. Es el
equivalente al 401 que REST devolveria en la siguiente request.

### Logs

El token en la URL se enmascara en los logs de uvicorn
(`access_token=[REDACTED]`, ver `app/config/logging.py`). Un proxy delante
del backend tiene que hacer lo mismo en su propio log.

## Eventos

### Sobre comun

Todo mensaje del servidor es un objeto JSON con dos campos:

```json
{ "type": "<tipo de evento>", "data": { ... } }
```

`type` dice como interpretar `data`: el cliente despacha por ese campo y no
por la forma del contenido. Los tipos estan en `WSEventType`
(`app/websocket/events.py`) y `WS_EVENT_TYPES` (`topics.ts`); el sobre lo
arma `build_event()` en el mismo archivo del backend.

| Tipo | Topico | Estado |
|---|---|---|
| `state_changed` | `reactor.state` | Definido (abajo) |
| `subscribed` | `realtime.samples` | Definido (abajo) |
| `sample` | `realtime.samples` | Definido (abajo) |
| `error` | `realtime.samples` | Definido (abajo) |

### `state_changed` (topico `reactor.state`)

Estado completo del reactor. Mismo schema que la respuesta de
`GET /api/v1/reactor-state` (`ReactorState` en
`app/domains/reactor_state/schemas.py`):

```json
{
  "type": "state_changed",
  "data": {
    "sermo": true,
    "status": "OPERACION",
    "updated_at": "2026-10-10T14:03:27.512000Z",
    "operation_id": "OP-2026-014",
    "source_connected": true
  }
}
```

| Campo | Tipo | Significado |
|---|---|---|
| `sermo` | `boolean` | Ultimo valor conocido de la senal SERMO: `true` = el reactor opera |
| `status` | `"OPERACION"` \| `"DETENIDO"` | `sermo` como se muestra. Siempre coincide con `sermo` |
| `updated_at` | `string` (ISO 8601, UTC) | Cuando cambio `sermo` por ultima vez: el timestamp que publico la FPGA si lo trajo, o el momento en que se recibio. Antes del primer cambio, la hora de arranque del backend. Un cambio de `source_connected` no lo mueve. **Con `sermo: true` es el inicio de la operacion en curso**: el backend la abre con ese mismo instante (lo usa el frontend para la hora de inicio y la duracion; lo verifica `test_con_sermo_on_updated_at_es_el_inicio_de_la_operacion`) |
| `operation_id` | `string` \| `null` | Operacion en curso. `null` siempre que `sermo` sea `false` |
| `source_connected` | `boolean` | Si el backend esta recibiendo la senal. `false` = "no se sabe si el reactor opera", que **no** es "detenido": `sermo` conserva el ultimo valor conocido |

**Cuando se envia:**

1. **Al conectarse**, como primer mensaje, con el estado actual. El cliente
   no tiene que esperar a que el reactor arranque o se detenga para saber en
   que estado esta, ni combinarlo con el GET.
2. **En cada cambio** de `sermo` (arranque o detencion del reactor) y de
   `source_connected` (el backend pierde o recupera el broker MQTT). Lo
   reciben todos los clientes conectados, el mismo mensaje.

Un SERMO repetido (reentrega del broker, mensaje retenido al reconectar) no
es un cambio y no se publica.

**Como interpretarlo.** Cada evento trae el estado **completo**, no la
diferencia con el anterior: el cliente reemplaza lo que tenia por `data`.
Por eso no importa recibir dos veces el mismo estado, cosa que puede pasar
justo al conectarse si coincide con un cambio. Lo que el servidor si
garantiza es no perder un cambio entre el estado inicial y el primer evento.

Si la conexion se cae, el cliente reconecta (ver codigos de cierre) y el
primer mensaje de la nueva conexion lo pone al dia: no hace falta consultar
el GET para rellenar el hueco.

## `realtime.samples`

Muestras del reactor en vivo (RF05). Existe **solo mientras el reactor
opera** (RF04): la regla la decide `ReactorStateService`, este topico solo la
consulta. Las muestras no se leen de la base: se reparten en el mismo proceso
apenas se guardan (ADR 0006), asi que lo que se ve en vivo es exactamente lo
que despues muestran los historicos de esa operacion.

### Ciclo de vida

1. El cliente se conecta (con token, como cualquier WS).
   - Reactor detenido: el servidor cierra con **`4409`** sin enviar nada.
   - Reactor operando: el primer mensaje es `subscribed` con la operacion en
     curso, **ninguna variable elegida** y las que llegan siempre
     (`always_variables`). Hasta que el cliente elija, las muestras traen
     solo esas.
2. El cliente manda `subscribe` con las variables que quiere ver. El servidor
   responde `subscribed` (o `error`) y desde la siguiente muestra envia esas
   mas `always_variables`. Se puede repetir cuantas veces haga falta **sin
   reconectar**.
3. Cada muestra guardada llega como `sample`, a ~1 Hz.
4. Al terminar la operacion (SERMO OFF) el servidor cierra con **`4409`**,
   despues de haber enviado las ultimas muestras. Perder la senal MQTT
   (`source_connected: false` en `reactor.state`) **no** corta el stream.

Un cliente nunca cambia de operacion: una operacion nueva es una conexion
nueva. El cliente descarta su buffer cuando cambia el `operation_id`, no en
cada reconexion: tras un corte de red dentro de la misma operacion conserva
lo que tenia, y el hueco queda a la vista porque el eje X es el `timestamp`.
Cada conexion nueva arranca **sin variables elegidas**, asi que al reconectar el
cliente tiene que volver a mandar `subscribe`.

### `subscribe` (cliente -> servidor)

```json
{ "type": "subscribe", "variables": ["LOGA1", "POTM4"] }
```

- `variables` es la **seleccion completa**, no un agregado: reemplaza la
  anterior. `[]` deja de recibir las variables elegidas sin cortar la
  conexion (`always_variables` sigue llegando).
- IDs del catalogo (`GET /api/v1/reactor-data/variables`).
- **Hasta 2** variables (RF05). Los repetidos cuentan una vez; el orden se
  conserva (Variable A, Variable B). `always_variables` no cuenta en ese
  tope, y elegir una de ellas es valido (llega una sola vez).
- Un pedido invalido responde `error` y **deja la seleccion anterior
  intacta**.

### `subscribed`

Confirma la seleccion vigente. Se envia al conectarse y como respuesta a cada
`subscribe` aceptado.

```json
{
  "type": "subscribed",
  "data": {
    "operation_id": "OP-2026-014",
    "variables": ["LOGA1", "POTM4"],
    "always_variables": ["POSBC1", "POSBC2", "POSBC3", "POSBC4", "NN1"]
  }
}
```

`always_variables` son las variables que viajan en **todas** las muestras, sin
pedirlas: las que la pantalla de Tiempo Real muestra en el panel del nucleo,
aparte del grafico (tarea 5.4). Hoy son las del grupo `SBC` (Barras de
Control) del catalogo y `NN1`, el nivel de moderador en el nucleo (el tanque
del panel). Las barras salen del catalogo por grupo (`ALWAYS_SENT_VARIABLES`
en `app/domains/realtime/service.py`), asi que una barra nueva aparece sin
cambiar el protocolo.

Las muestras reflejan la seleccion vigente al momento de publicarse: puede
llegar una muestra con la seleccion nueva un instante antes que su
`subscribed`.

### `sample`

```json
{
  "type": "sample",
  "data": {
    "operation_id": "OP-2026-014",
    "timestamp": "2026-11-03T14:03:27.512000Z",
    "values": {
      "LOGA1": 1032.5, "POTM4": 5.1,
      "POSBC1": 58.2, "POSBC2": 54.7, "POSBC3": 49.4, "POSBC4": 46.8,
      "NN1": 98.0
    }
  }
}
```

| Campo | Tipo | Significado |
|---|---|---|
| `operation_id` | `string` | Operacion a la que pertenece la muestra |
| `timestamp` | `string` (ISO 8601, UTC) | Momento en que se tomo la muestra; es el que queda en la base |
| `values` | `{ [id]: number \| null }` | Las variables elegidas y despues las de `always_variables`, por ID del catalogo. `null` = el canal no publico nada en esa muestra (no es un 0 medido) |

Schemas en `app/domains/realtime/schemas.py`.

`GET /historicals/operations/{id}/samples` devuelve sus muestras con esta misma
forma (`RealtimeSample`), para que el frontend use el mismo buffer y los mismos
tipos en Tiempo Real y en Historicos. Si cambia este evento, cambia tambien esa
respuesta.

### `error`

Un mensaje del cliente que no se pudo atender. La conexion sigue abierta.

```json
{
  "type": "error",
  "data": { "code": "too_many_variables", "message": "Se pueden seguir hasta 2 variables a la vez" }
}
```

| `code` | Cuando |
|---|---|
| `invalid_message` | No es JSON, o no tiene la forma de `subscribe` |
| `unknown_variable` | Algun ID no existe en el catalogo |
| `too_many_variables` | Mas de 2 variables |

`message` es texto para humanos; el cliente decide por `code`.

### Costo por cliente

Cada muestra se arma y serializa **una vez por seleccion distinta**, no por
cliente (`ConnectionManager.broadcast_each`): 100 clientes mirando las mismas
dos variables cuestan una serializacion. Un cliente sin variables elegidas
recibe solo `always_variables`.
