# Backend — SSE RA-0 (FastAPI)

## Desarrollo local

```
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
uvicorn app.main:app --reload
```

Si ya tenias un `.env`, despues de cada pull comparalo con `.env.example`
(`diff .env.example .env`) y agrega las variables que falten: el `.env` no
esta en git y no se actualiza solo. Desde la tarea 1.4, `CAS_SERVICE_URL` es
obligatoria y sin ella el backend no arranca; en desarrollo va
`CAS_SERVICE_URL=http://localhost:5173`.

## Autenticacion con CAS y sesion

El login es con el Autenticador de la UNC (CAS) y la sesion es una cookie
httpOnly que apunta a una fila de `user_sessions` (ADR 0003). No hay JWT ni
tokens. En desarrollo, CAS es el mock de `docker compose`
(`infra/cas-mock`, ver el README de la raiz).

| Variable | Valor en desarrollo | Para que |
|---|---|---|
| `CAS_URL` | `http://localhost:8081` | Base de CAS para el navegador (redirecciones a `/login` y `/logout`). Por defecto, `https://autenticar.unc.edu.ar`. |
| `CAS_INTERNAL_URL` | `http://cas-mock:8081` | Base de CAS para el backend (validacion de tickets). Vacia: se usa `CAS_URL`. Fuera de Docker, vacia. |
| `CAS_SERVICE_URL` | `http://localhost:5173` | **Obligatoria.** Origen publico del SSE, sin barra final. El service registrado en CAS es `{CAS_SERVICE_URL}/api/v1/auth/validate`, y es el unico `Origin` que aceptan los WebSocket. |
| `CAS_TIMEOUT_SECONDS` | `5` | Espera maxima al validar un ticket. |
| `CAS_SLO_ENABLED` | `true` | Atiende el `POST` de Single Logout que manda CAS. |
| `SESSION_COOKIE_NAME` | `sse_session` | Nombre de la cookie de sesion. |
| `SESSION_COOKIE_SECURE` | `false` | `true` en todo entorno con HTTPS. Con `true`, el navegador no manda la cookie a `http://localhost`. |
| `SESSION_IDLE_MINUTES` | `5` | Inactividad maxima. Solo la extiende `POST /auth/activity`, no las demas requests (ADR 0007). Minimo `2`: un valor menor falla al arrancar. |
| `SESSION_MAX_HOURS` | `12` | Vida maxima de una sesion. |

En el navegador el SSE se usa siempre por `http://localhost:5173`, el
frontend (su proxy de Vite manda `/api` aca). `http://localhost:8000` queda
para `/docs` y `curl`. Para `curl` hay una sesion de desarrollo que no pasa
por CAS:

```
COOKIE=$(docker compose exec -T backend python /scripts/dev/dev_session.py)
curl -b "sse_session=$COOKIE" http://localhost:8000/api/v1/auth/me
```

`--user` y `--hours` cambian el `_id` y la duracion. Sin sesion, la API
responde 418; los `POST` necesitan `X-Client-Ajax: 1` y los WebSocket
`Origin: <CAS_SERVICE_URL>`. `scripts/perf/realtime_latency.py` abre su
sesion igual.

La sesion vence a los `SESSION_IDLE_MINUTES` sin avisar actividad, aunque se
la siga usando: para mantenerla viva,

```
curl -X POST -H "X-Client-Ajax: 1" -b "sse_session=$COOKIE" http://localhost:8000/api/v1/auth/activity
```

## Detras de nginx

La auditoria (`audit_logs`, RNF03) guarda la IP de quien hace cada request.
Detras de un proxy esa IP es la del proxy, salvo que uvicorn lea
`X-Forwarded-For`:

```
uvicorn app.main:app --proxy-headers --forwarded-allow-ips=<ip de nginx>
```

`--forwarded-allow-ips` tiene que ser solo la IP de nginx: con `*`,
cualquiera que llegue directo al backend podria poner la IP que quiera en
la auditoria. En desarrollo (`docker compose`) no hace falta. El despliegue
de prueba (`docker-compose.deploy.yml`, ver `infra/nginx/README.md`) ya lo
corre asi, con la IP fija de nginx.

## Migraciones

```
alembic upgrade head        # aplica el esquema
alembic downgrade -1        # revierte la ultima migracion
alembic revision --autogenerate -m "descripcion"
```

`migrations/env.py` toma la URL de `Settings.database_url` (variable
`DATABASE_URL`), no de `alembic.ini`, e importa todos los modelos de dominio
antes del autogenerate. Al agregar un modelo nuevo alcanza con dejarlo en
`app/domains/<dominio>/models.py`: se descubre solo.

## Senal SERMO y toma de datos

El estado de operacion del reactor **no** se deriva de la base: llega como
mensaje MQTT publicado por una FPGA. Al recibirlo, el backend abre la
operacion y arranca la toma de datos (ver
`docs/decisions/0004-representacion-sermo.md` y el contrato en
`docs/architecture/mqtt-protocol.md`).

Las piezas:

| | |
|---|---|
| `app/mqtt/` | Suscripcion al broker y parseo del payload |
| `app/domains/reactor_state/` | Interpreta la senal; unico que abre/cierra operaciones |
| `app/domains/reactor_data/acquisition.py` | Bucle que escribe `reactor_samples` a 1 Hz |
| `app/domains/reactor_data/sources/` | De donde salen las muestras (simulada / PC principal) |
| `app/composition.py` | Arma todo; se engancha al lifespan de FastAPI |

`MQTT_ENABLED=false` levanta el backend sin ingesta, para trabajar contra
datos ya cargados con `seed.py` sin necesitar un broker.

## Herramientas de desarrollo (`scripts/`)

Emulan las partes del reactor que son externas al proyecto. Sin ellas no hay
datos para probar RF04 (tiempo real) ni RF05 (graficos).

Viven en `scripts/` (raiz del repo) pero necesitan importar `app`, asi que se
ejecutan **dentro del contenedor del backend**, que las ve montadas en
`/scripts`.

### FPGA simulada (`scripts/mqtt/fpga.py`)

```
docker compose exec backend python /scripts/mqtt/fpga.py start
docker compose exec backend python /scripts/mqtt/fpga.py status
docker compose exec backend python /scripts/mqtt/fpga.py stop
```

El lanzador (`scripts/launcher`) lo usa tal cual desde su seccion "Reactor
simulado" y desde `python3 -m sse_launcher fpga start|stop|status`, que
ademas esperan a que el backend abra o cierre la operacion.

`start` publica SERMO = true en el topico `ra0/sermo`; el **backend** es el
que abre la operacion y arranca la toma de datos al recibirlo. `stop` publica
false y el backend detiene la toma y cierra la operacion. Opciones utiles:
`--name`, `--operator`, `--notes` en `start`, y `--format short` para publicar
el payload minimo (`1`/`0`) en vez del JSON completo.

`status` muestra las dos caras: el mensaje retenido que hay en el broker y lo
que hizo el backend en la base. Que no coincidan es el sintoma de que el
backend no esta recibiendo la senal.

Este script **no escribe en la base**. Antes existia `scripts/db/simulator.py`
que abria la operacion e insertaba las muestras el mismo; se reemplazo a
proposito, para que el camino que se prueba en desarrollo sea el mismo que va
a correr en el reactor y no uno paralelo que saltea el modulo a validar.

Consecuencias practicas:

- El backend tiene que estar levantado para que `start` haga algo. Si no lo
  esta, el mensaje queda **retenido** en el broker y el backend lo recibe
  apenas arranca — que es exactamente lo que pasaria si se reiniciara el
  servidor durante un ensayo.
- Reiniciar el backend con una operacion en curso la parte en dos: la anterior
  se cierra al arrancar y el retenido abre una nueva. Es intencional, ver
  ADR 0004.
- Solo puede haber una operacion abierta a la vez, garantizado por un indice
  unico parcial en `operations`.

Los valores no son ruido aleatorio: son una superposicion de senoidales sobre
el valor nominal de cada variable (port de `generateSeries()` del prototipo de
frontend), acotada al rango `min`/`max` del catalogo. Eso da curvas suaves,
donde cada muestra se parece a la anterior, que es lo que necesitan los
graficos de RF05. Es determinista: la misma operacion genera siempre la misma
serie. El generador vive en
`app/domains/reactor_data/sources/simulated.py` y lo reutiliza el seed, para
que un historico y una operacion en vivo tengan la misma forma.

### Datos historicos de arranque

```
docker compose exec backend python /scripts/db/seed.py
docker compose exec backend python /scripts/db/seed.py --operations 3
docker compose exec backend python /scripts/db/seed.py --reset
```

Carga operaciones ya **cerradas** (no afectan al estado del reactor) con sus
muestras a 1 Hz, para que las pantallas de historicos no arranquen vacias.
Por defecto son 5 operaciones, unas 43.000 muestras en total; `--interval`
sube el espaciado entre muestras si se quieren menos filas. `--reset` **borra
todas** las operaciones y muestras antes de cargar.

### Espera de disponibilidad de Postgres

```
docker compose exec backend python /scripts/db/wait_for_db.py --timeout 60
```

Bloquea hasta que la base responda un `select 1`, o sale con codigo 1 al
agotarse el plazo. Util antes de correr migraciones en CI o desde un venv
local, donde no aplica el healthcheck de Compose.

## Tests

```
docker compose exec backend pytest
```

Los tests que necesitan base (fixture `db_session`, ver `tests/conftest.py`)
usan Postgres real en una base aparte: la de `DATABASE_URL` con el sufijo
`_test` (`sse_ra0_test`), que se crea sola la primera vez. Su esquema se borra
y se recrea en cada corrida, y cada test corre en una transaccion que se
deshace al terminar, asi que nunca tocan la base de desarrollo. Para apuntar a
otro servidor, definir `TEST_DATABASE_URL` (tiene que terminar en `_test`).
El resto de la suite corre sin base.

Ver la organizacion por dominios en `app/domains/`. Cada dominio agrupa
router, service, schemas, models y repository — no hay carpetas
transversales `controllers/`, `services/`, `models/` a nivel raiz.
