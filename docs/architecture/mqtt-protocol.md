# Contrato MQTT — senal SERMO

Contrato entre la **FPGA** (publica) y el **backend** (consume). Cambiar algo
de este documento implica cambiar el firmware, asi que no se toca sin
acordarlo con quien lo programa.

La decision de usar MQTT y el porque de cada parametro estan en
`docs/decisions/0004-representacion-sermo.md`.

## Topico

| | |
|---|---|
| Topico | `ra0/sermo` (configurable: `MQTT_TOPIC_SERMO`) |
| QoS | 1 (at-least-once) |
| Retenido | si (`retain = true`) |
| Publica | la FPGA |
| Consume | el backend (`app/mqtt/client.py`) |

El nombre por defecto esta en `app/mqtt/topics.py`. **No confundir con los
topicos de WebSocket** (`reactor.state`, `realtime.samples`), que son de la
comunicacion backend -> navegador y estan en `websocket-protocol.md`.

Que el mensaje sea **retenido** es parte del contrato, no un detalle: es lo
que permite que un backend recien arrancado sepa si el reactor esta operando
sin esperar a la proxima transicion.

## Payload

Forma completa:

```json
{
  "sermo": true,
  "timestamp": "2026-09-30T15:58:07.793663+00:00",
  "source": "fpga-ra0",
  "operation": {
    "name": "Practica Reactores I",
    "operator": "Dr. R. Perez",
    "notes": "Sesion practica con estudiantes de grado."
  }
}
```

| Campo | Obligatorio | Descripcion |
|---|---|---|
| `sermo` | si | `true` = el reactor opera, `false` = detenido |
| `timestamp` | no | ISO-8601. Sin offset se interpreta UTC. Si falta, o si es posterior a la recepcion, el backend usa su reloj (ver "Hora de la transicion") |
| `source` | no | Identificador del publicador. Solo informativo |
| `operation` | no | Metadatos del ensayo. Solo se usan cuando `sermo = true`. Nunca invalidan el mensaje: lo que no es texto se ignora, los caracteres de control se reemplazan por espacios y cada campo se recorta (`name` 200, `operator` 120, `notes` 2000 caracteres) |

### Forma corta

Tambien se acepta un payload de un solo valor, que es lo que suele emitir un
dispositivo embebido:

```
1   true   on   yes     ->  sermo = true
0   false  off  no      ->  sermo = false
```

Sin distincion de mayusculas. No lleva metadatos: la operacion se abre con
nombre generado y operador por defecto.

### Que NO es una senal

- **Payload vacio.** Es como el broker borra un mensaje retenido. Significa
  "no se sabe", no "el reactor esta detenido": se descarta sin cambiar nada.
  Interpretarlo como `false` apagaria el tiempo real sin que nadie lo pida.
- **Cualquier payload no interpretable.** Se registra en el log y se descarta;
  la suscripcion sigue viva, porque cortarla haria perder la proxima
  transicion valida.

## Comportamiento del backend

1. **Idempotente.** Solo actua cuando el valor de `sermo` cambia. Un mensaje
   repetido (reentrega de QoS 1, o el retenido al reconectar) no abre una
   operacion nueva.
2. **`sermo: true`** -> abre una fila en `operations` (`ended_at = NULL`) y
   arranca la toma de datos a 1 Hz sobre `reactor_samples`.
3. **`sermo: false`** -> detiene la toma de datos y despues cierra la
   operacion, en ese orden. Con antirrebote: el cierre se confirma recien
   `SERMO_END_DEBOUNCE_SECONDS` (2 s) despues, y un `sermo: true` que llega
   antes retoma la misma operacion en vez de abrir otra. La toma de datos se
   corta igual en el acto, y el cierre queda con la hora del OFF; lo unico
   que se demora es el aviso (`reactor.state`, el fin del tiempo real). Un
   OFF repetido durante el plazo no lo corre. Sin antirrebote, una senal que
   rebota partia el ensayo en muchas operaciones de una o ninguna muestra.
4. **Sin conexion al broker** -> conserva el ultimo valor conocido y lo marca
   como no confiable (`source_connected: false`). No detiene la toma de datos:
   perder el broker no significa que el reactor se haya detenido.
5. **Reconexion** con backoff exponencial de 1 s a 30 s.

### Hora de la transicion

El `timestamp` es la hora del reloj de la FPGA, y las muestras llevan la del
servidor. Para que todas las muestras queden dentro de la ventana
`[inicio, fin)` de su operacion (que es lo que muestran y exportan los
historicos):

- una hora **posterior a la recepcion** no se usa: la transicion toma la hora
  en que llego. Una transicion no puede ocurrir en el futuro, y un ON
  adelantado hacia empezar la operacion despues de sus propias muestras;
- el **cierre** nunca queda antes del inicio de la operacion ni de su ultima
  muestra: si el OFF trae una hora anterior, se cierra justo despues de la
  ultima muestra. Lo garantiza tambien un `CHECK (ended_at >= started_at)` en
  la base.

En los dos casos queda un warning en el log: es la senal de que el reloj de
la FPGA esta desfasado.

## Configuracion

Todo en `apps/backend/.env` (ver `.env.example`):

```
MQTT_ENABLED=true          # false levanta el backend sin ingesta
MQTT_HOST=mqtt
MQTT_PORT=1883
MQTT_TOPIC_SERMO=ra0/sermo
MQTT_QOS=1
MQTT_CLIENT_ID=sse-backend # debe ser unico por cliente
# MQTT_USERNAME= / MQTT_PASSWORD=   (el broker de desarrollo es anonimo)
```

## Probarlo sin la FPGA

`scripts/mqtt/fpga.py` publica en el mismo topico con el mismo contrato:

```
docker compose exec backend python /scripts/mqtt/fpga.py start
docker compose exec backend python /scripts/mqtt/fpga.py status
docker compose exec backend python /scripts/mqtt/fpga.py stop
docker compose exec backend python /scripts/mqtt/fpga.py --format short start
```
