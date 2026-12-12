# Arquitectura — SSE RA-0

## Confirmado (por el usuario)

- Monorepo. Backend Python + FastAPI, estilo "API modular monolitica"
  organizada por dominios. Comunicacion REST + WebSockets. Base de datos
  PostgreSQL. Frontend React + TypeScript, cliente unicamente web. Sesion
  de servidor iniciada con el Autenticador de la UNC (CAS); sin roles, todos
  los usuarios tienen el mismo privilegio. Desarrollo local con Docker
  Compose. Tests unitarios solamente (sin integracion/E2E confirmados).
- Modelo de datos operativos: tabla ancha, una fila por muestra temporal
  (~1 muestra/segundo), una columna por variable (~30 variables). Mismo
  esquema para tiempo real e historicos.
- Regla de negocio central: la señal SERMO habilita/deshabilita el modulo
  de tiempo real (RF04); en falso quedan disponibles los historicos.
- Origen de SERMO: una FPGA publica la señal por **MQTT**; al recibirla
  el backend abre la operacion y arranca la toma de datos desde la PC
  principal del reactor. La base de datos es proyeccion de esa señal, no
  su fuente. Ver `docs/decisions/0004-representacion-sermo.md` y el
  contrato en `docs/architecture/mqtt-protocol.md`.
- Tiempo real sin consultar Postgres: las transiciones de SERMO llegan por
  push MQTT y las muestras se publican en el mismo proceso apenas se
  guardan (`register_listener()` en `ReactorStateService` y en
  `AcquisitionService`). Ni polling ni LISTEN/NOTIFY; este ultimo queda como
  salida si se pasa a varios procesos. Ver
  `docs/decisions/0006-mecanismo-lectura-tiempo-real.md`.
- Latencia objetivo <= 2s (RNF01), ~100 usuarios concurrentes (criterio
  no funcional del pedido de estructura; la SRS original menciona 40).
- **RF08 (sugerencias y reportes de error) queda fuera de alcance** por
  decision del equipo. Se retiro el stub (endpoint `POST /reports`, tabla
  `reports` y pantalla de Sugerencias) en la tarea 6.1; la migracion
  `c4e8a1f05b37` borra la tabla.
- Cierre de sesion por inactividad (Milestone 4): a los 5 minutos sin
  actividad (`SESSION_IDLE_MINUTES`), con un aviso 60 s antes. Cuenta como
  actividad la interaccion con la pagina y mirar Tiempo Real en vivo con la
  pestana visible; las requests automaticas no. Solo
  `POST /api/v1/auth/activity` actualiza `last_seen_at`, y el servidor
  rechaza la sesion inactiva por su cuenta (418 / 1008 `session_idle`). El
  cierre es el logout de siempre: cierra tambien la sesion de CAS. Las
  pestanas se sincronizan con `BroadcastChannel`. Ver
  `docs/decisions/0007-inactividad-de-sesion.md`.
- Lanzador del SSE (Milestone 9): un acceso directo de Linux que abre una
  ventana para levantar y bajar el stack, sin terminal, para docentes,
  operadores y el equipo. Python 3.10+ con tkinter, solo la libreria
  estandar, en `scripts/launcher/`: un nucleo sin interfaz que usan la
  ventana, la linea de comandos y `scripts/dev/up.sh`. Hoy levanta solo el
  perfil de desarrollo (`docker-compose.yml`, proyecto `sse-ra0` fijado con
  `-p`), con un reactor simulado que publica SERMO con
  `scripts/mqtt/fpga.py`; el de produccion se suma con sus imagenes y nunca
  simula la FPGA. El estado sale de `docker compose ps`, del frontend y del
  SERMO retenido, nunca de un archivo propio. Bajar es `docker compose down`:
  nunca borra datos. Si Docker esta apagado lo arranca; no agrega al
  usuario al grupo `docker`. `scripts/launcher/install.sh` lo instala en el
  menu de aplicaciones del usuario, sin `sudo`, despues de revisar los
  requisitos. Ver `docs/decisions/0009-lanzador-del-sse.md`.

## Verificacion del RNF01 (latencia de 2 s o menos)

Medido en la tarea 3.8, el 18/11/2026. **Se cumple con margen**: con 100
clientes conectados a la vez, la peor muestra tardo 1,07 s en verse en
pantalla, y el 99 % llego en menos de 0,41 s.

### Que se mide

Desde que **se toma la muestra** hasta que **se pinta en la pantalla**. El
`timestamp` de cada muestra se fija en el backend al leerla, antes del
INSERT, asi que la cifra incluye todo el camino: lectura, INSERT en
Postgres, reparto (`RealtimeService`), WebSocket, red, React y el pintado.
Es mas exigente que "desde el INSERT", como pedia la tarea.

Dos herramientas, que quedan en el repo para volver a medir:

- **Medidor del navegador** (`features/realtime/hooks/useLatencyProbe.ts`):
  se activa abriendo `/realtime?latencia`. Mide `hora actual - timestamp de
  la muestra` en el frame siguiente al render que la dibujo, y escribe el
  resumen en la consola cada 60 muestras. `__sseLatency.summary()` y
  `__sseLatency.slow()` lo consultan a mano. Las mediciones tomadas con la
  pestana oculta se cuentan aparte (`hidden`) y no entran en el resumen (ver
  "Pestana oculta").
- **Carga de clientes** (`scripts/perf/realtime_latency.py`): abre N
  WebSocket a `/realtime/ws` suscriptos a 2 variables y mide la latencia
  hasta que reciben cada muestra. No cuenta el render. Informa si el
  servidor corto a algun cliente por lento (1013). Cada cliente usa su
  propia sesion de desarrollo, como una persona distinta: una sesion admite
  hasta `WS_MAX_CONNECTIONS_PER_SESSION` (20) conexiones.

```
docker compose exec backend python /scripts/mqtt/fpga.py start
docker compose exec backend python /scripts/perf/realtime_latency.py --clients 1,10,50,100,200 --seconds 60
# y en el navegador: /realtime?latencia, con la consola abierta ANTES de cargar
```

### Entorno

Todo en la misma maquina: notebook AMD Ryzen 5 7520U (4 nucleos, 8 hilos),
13 GiB de RAM, Docker 29.1. Backend, Postgres, Mosquitto, el simulador de la
FPGA, el generador de carga y Firefox compiten por la misma CPU. Stack de
**desarrollo**: `uvicorn --reload` con un worker y React sin optimizar
(`vite dev`). Variables: Potencia y LogA1, a 1 Hz.

### Resultados

**Hasta el cliente** (script, 60 s por fila; latencias en ms):

| Clientes | Muestras | p50 | p95 | p99 | Max | > 2 s | Cortados |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 60 | 9,6 | 11,5 | 11,9 | 12,3 | 0 | 0 |
| 10 | 600 | 9,7 | 11,8 | 12,3 | 12,8 | 0 | 0 |
| 50 | 3.000 | 11,4 | 16,6 | 18,3 | 19,6 | 0 | 0 |
| 100 | 6.000 | 14,1 | 21,0 | 22,7 | 24,6 | 0 | 0 |
| 200 | 12.000 | 16,9 | 31,1 | 89,4 | 94,6 | 0 | 0 |

**Hasta la pantalla** (medidor del navegador, Firefox; latencias en ms):

| Escenario | Mediciones | p50 | p95 | p99 | Max | > 2 s |
|---|---:|---:|---:|---:|---:|---:|
| Solo el navegador, 5 min | 300 | 38 | 48 | 54 | 150 | 0 |
| Navegador + 100 clientes, 3 min | 192 | 97 | 114 | 407 | 1.065 | 0 |

En esa misma corrida de 3 minutos, los 100 clientes del script midieron
p50 11,8, p95 18,6, p99 126,9 y maximo 134,2 ms, sin cortes.

### Lectura

- El reparto escala bien hasta la concurrencia del pedido: de 1 a 100
  clientes la mediana pasa de 10 a 14 ms. Con 200 aparece una cola (p99 de
  89 ms) por servir a todos desde un solo proceso, todavia 20 veces por
  debajo del limite. Ningun cliente fue cortado por lento.
- La mayor parte de la latencia que ve el usuario esta en el navegador:
  unos 30 ms de React y pintado en reposo. La agrupacion por frame de
  `useRealtimeSocket` y el medir un frame despues suman hasta dos frames.
- Con carga, la mediana en pantalla sube de 38 a 97 ms porque el navegador
  comparte la CPU con el backend y con los 100 clientes. En produccion cada
  usuario corre en su propia maquina, asi que esta medicion es pesimista.

### Pestana oculta

Con la pestana oculta (otra pestana u otra aplicacion al frente) el
navegador deja de pintar o lo espacia cada vez mas, y una medicion de ese
momento mide eso y no la transmision: en una prueba controlada dieron entre
1,4 y 16,5 s, creciendo al doble de una a la otra. El medidor las detecta
(`visibilitychange`) y las cuenta aparte. En la prueba quedaron 10
mediciones marcadas como ocultas, entre ellas todas las de mas de 2 s; de
las que siguieron contando, la peor fue de 587 ms. Para el RNF01 no cuentan: es la
latencia hasta lo que el usuario esta mirando, y al volver a la pestana se
dibuja el dato al dia en el frame siguiente.

Una primera corrida sin ese control dio 2 mediciones de mas de 2 s al
principio. Desaparecieron al abrir la consola del navegador ANTES de cargar
la pagina: eran el bloqueo de abrir las herramientas de desarrollo con la
pagina ya cargada, no la transmision. Por eso el protocolo pide abrirla
primero.

### Limites de esta medicion

- **Una sola maquina**: no hay red real ni relojes distintos. En el
  despliegue, el navegador y el servidor van a estar en maquinas distintas:
  hay que volver a medir alli, con los relojes sincronizados por NTP (el
  medidor resta horas de dos relojes).
- **Stack de desarrollo**: un build de produccion deberia dar menos, no mas.
- **Un worker de uvicorn** es condicion del diseno (ver "Riesgos"); la
  medicion vale para esa configuracion.
- No se midio con un navegador por cliente: los 100 clientes del script no
  renderizan. El costo de render es por usuario y no depende de cuantos haya.

## Asumido (marcar como pendiente de confirmar)

- Framework de build del frontend: **Vite** (no fue confirmado
  explicitamente, solo "React + TypeScript"). Se elige por simplicidad
  para una SPA sin necesidad de SSR.
- Libreria de fetching/estado de servidor: **TanStack Query** para REST.
- Libreria de graficos: NO definida (a proposito). Ver
  `docs/decisions/0002-chart-library-deferred.md`.
- Exportacion (tarea 5.8): el PNG se genera en el navegador
  (`ChartHandle.toImage()`: SVG -> canvas -> PNG, ver
  `apps/frontend/src/components/charts/README.md`) y el backend solo deja
  constancia con `POST /exports/log`. El CSV de un historico lo genera el
  backend en streaming (`GET /historicals/operations/{id}/samples.csv`,
  separado por `;` y con coma decimal, para planillas en espanol) y lo
  registra el mismo endpoint. Ambos quedan en `audit_logs` (RNF03).
- Login: el SSE delega el inicio de sesion en el Autenticador de la UNC
  (Apereo CAS), siguiendo el patron de los templates de la UNC. El backend
  recibe y valida el ticket de CAS, crea una sesion de servidor en Postgres
  (`user_sessions`) y la identifica con la cookie `sse_session`; el
  navegador nunca maneja tokens. Puede ingresar toda persona que CAS
  autentique. En desarrollo, sin dominio ni alta en la UNC, se usa un CAS
  simulado (`infra/cas-mock/`, tarea 1.6) que nunca forma parte de un
  despliegue. Ver `docs/decisions/0003-autenticacion-con-cas.md`.
- Formato exacto del mensaje MQTT de la FPGA y protocolo de lectura de la
  PC principal (pull vs. push): sin confirmar. El backend acepta hoy un
  superconjunto de formatos probables y la fuente de muestras esta detras
  de un puerto (`domains/reactor_data/sources/`) para que definirlo no
  toque el resto. Ver ADR 0004, seccion "pendiente de confirmar".
- Despliegue de prueba (tarea 1.14, `docker-compose.deploy.yml`): el stack
  de desarrollo detras de nginx con TLS, en el dominio publico del SSE y
  contra el Autenticador real, sin el mock. Lo exige CAS, que solo registra
  servicios con URL HTTPS. nginx sirve SPA y API bajo el mismo origen:
  - `/` es el build del SPA, con fallback a `index.html`;
  - `/api/` va al backend, incluidos los WebSocket.

  uvicorn corre con `--proxy-headers` y le cree el `X-Forwarded-For` solo a
  nginx, para que la auditoria registre la IP real. El ticket de CAS se
  enmascara tambien en el log de nginx. Ver `infra/nginx/README.md`.
  Lo que falta para produccion esta en `infra/nginx/README.md`, seccion
  "Pendientes para produccion".
- Catalogo de ~30 variables del reactor: se tomo como referencia el mock
  del prototipo de frontend (`SSE V1.zip`, `mockData.jsx`). La lista real
  de variables/IDs/unidades debe confirmarse con el SIR/SSO antes de
  cerrar el modelo de datos (`app/domains/reactor_data/`).
- Bloqueo por intentos fallidos (RF03): queda a cargo de CAS. El SSE nunca
  recibe la contrasena, asi que no puede contar intentos (ADR 0003).

## Riesgos de esta estructura

- La tabla ancha `reactor_samples` (~30 columnas) requiere migraciones
  cada vez que se agrega/renombra una variable; si el listado de
  variables cambia con frecuencia, evaluar una tabla mas flexible
  (a costa de queries mas caras) — no se cambia ahora por no tener
  evidencia de que las variables sean inestables.
- Los dominios `realtime` y `reactor_state` estan separados a proposito
  (single responsibility), pero exige disciplina para no duplicar logica
  de gating por SERMO en ambos — toda la logica de "esta habilitado el
  tiempo real" debe vivir en un solo lugar. Hoy ese lugar es
  `ReactorStateService`; `domains/realtime` debe preguntarle en vez de
  reimplementar la regla, y `GET /realtime/status` (stub) tiene que
  definirse o eliminarse para no volverse una segunda fuente de verdad.
- El estado de SERMO vive en memoria del proceso del backend. Correr mas
  de un worker de uvicorn daria una copia por worker, cada una con su
  propia toma de datos escribiendo las mismas muestras. El backend corre
  con un worker y el tiempo real depende de eso: cambiarlo requiere pasar
  el aviso de muestras y de SERMO a LISTEN/NOTIFY (ver ADR 0006).
- **Muchas descargas de CSV a la vez frenan la API** (abierto, diciembre
  de 2026). Ver "Descargas de CSV simultaneas" abajo.

### Descargas de CSV simultaneas

**Situacion.** El CSV de historicos
(`GET /historicals/operations/{id}/samples.csv`) se arma en Python: cada
valor pasa por `repr()`, se le cambia el punto por la coma decimal y se
escribe con el modulo `csv` (`app/domains/historicals/csv_export.py`). Es
trabajo de CPU, unos 0,6 s por una operacion completa de ~8 500 muestras y
~1 s por una de ~11 000, y corre en el unico proceso del backend. Python
ejecuta un solo hilo a la vez, asi que mientras se generan varios CSV, el
resto de la API (login, historicos, tiempo real) espera su turno.

Medido en el despliegue de prueba, detras de nginx: 30 descargas completas
en paralelo, de 15 usuarios distintos, terminan todas bien (200, sin
errores de base), pero durante esos segundos un `GET /auth/me` de otro
usuario tarda entre 2 y 6 s en vez de milisegundos. Es lo que pasaria si
una clase entera exporta el mismo ensayo a la vez.

**Lo que ya esta resuelto** (no es parte de este riesgo):

- La base no se agota: el CSV se lee por tandas y la conexion vuelve al
  pool entre tanda y tanda (`SampleRepository.stream_window`). Antes, 15
  descargas lentas dejaban a toda la API respondiendo 500.
- Una sola persona no puede provocarlo: hasta
  `EXPORTS_MAX_CONCURRENT_PER_USER` (2) descargas en curso por usuario; la
  siguiente recibe 429 (`app/domains/exports/limits.py`).
- La toma de datos y las transiciones de SERMO usan un pool de conexiones
  propio (`app/db/session.py`): no se frenan por la carga de la API.

Lo que queda es solo CPU, con muchos usuarios distintos a la vez.

**Opciones evaluadas** (ninguna implementada):

1. **Que Postgres arme el CSV** con `COPY (SELECT ...) TO STDOUT`, por
   tandas como hoy. Postgres formatea numeros, fechas y vacios en C, en su
   propio proceso (que puede usar otros nucleos), y el backend solo pasa
   bytes al cliente. Ataca la causa y sirve para cualquier combinacion de
   descargas. Contra: cambia un poco el formato de algunos numeros (`1.0`
   sale como `1` y no como `1,0`; la planilla los lee igual) y hay que
   ajustar los tests del formato. **Es la recomendada.**
2. **Cache de CSV ya generados.** Una operacion cerrada no cambia: el CSV
   se guarda en disco la primera vez y las siguientes se sirve como
   archivo, casi sin CPU. Rinde mucho si una clase baja el mismo ensayo con
   la misma ventana y variables, y nada si cada uno elige otra. Hay que
   acotar el espacio en disco y borrar lo viejo. Complementa a la 1.
3. **Cola en lugar de 429.** Un tope global de 2 o 3 generaciones a la vez,
   y las demas esperan su turno. La API queda agil, pero las descargas
   tardan mas cuando hay muchas: reparte la espera, no la reduce.
4. **Generar en otro proceso** (un pool de procesos o un worker aparte).
   Funciona, pero agrega bastante complejidad para lo que resuelve la 1.

Antes de elegir conviene medir cuanto de ese segundo por CSV es el formateo
en Python y cuanto la lectura de la base: si casi todo es formateo, la
opcion 1 deberia dejar la API respondiendo en milisegundos aun con 30
descargas en paralelo.

## Evoluciones futuras

- Imagenes Docker de produccion (multi-stage). El despliegue de prueba usa
  las de desarrollo detras de `infra/nginx/`. Con ellas se suma el perfil
  de produccion del lanzador, sin FPGA simulada (ADR 0009).
- Redis para pub-sub de WebSocket si crece la concurrencia.
- Tests de integracion/E2E si el alcance del proyecto lo requiere mas adelante.
