# SSE — Sistema de Soporte a la Ensenanza · Reactor Nuclear RA-0

Monorepo del Proyecto Integrador (Ingenieria en Computacion, UNC — CUTN).
Subsistema del SIR (Sistema Informatico del Reactor) del RA-0: adquiere,
almacena, consulta y visualiza datos operativos con fines educativos.
El SSE **no** controla ni interviene sobre la operacion del reactor.

## Estructura

- `apps/backend` — API FastAPI (Python), modular por dominios.
- `apps/frontend` — SPA React + TypeScript.
- `infra/docker` — Dockerfiles e infraestructura de contenedores.
- `infra/cas-mock` — CAS simulado para iniciar sesion en local (solo desarrollo).
- `infra/nginx` — reverse proxy con TLS del despliegue de prueba
  (`docker-compose.deploy.yml`), con el Autenticador real de la UNC.
- `docs/` — arquitectura, decisiones (ADR), manual de usuario, contrato API/WS.
- `scripts/` — scripts de desarrollo y de base de datos.

Ver el detalle de decisiones y supuestos en `docs/architecture/overview.md`
y en `docs/decisions/`.

## Quickstart (desarrollo local)

### Lanzador

En Linux, la forma mas simple de levantar el SSE es el lanzador: una ventana
que lo levanta y lo baja, muestra el estado de cada servicio, lo abre en el
navegador y enciende un reactor simulado para registrar operaciones de
prueba y ver el tiempo real. No hace falta saber de Docker ni usar la
terminal despues de instalarlo.

Se instala una vez, para el usuario que lo corre (sin `sudo`):

```
scripts/launcher/install.sh               # aparece como "SSE RA-0" en el menu
scripts/launcher/install.sh --escritorio  # ademas, en el Escritorio
scripts/launcher/install.sh --desinstalar # lo quita; no toca el SSE ni sus datos
```

Antes revisa Python 3.10+, tkinter, Docker, Compose v2 y el grupo `docker`,
y dice el comando exacto para lo que falte. Despues, "SSE RA-0" en el menu
de aplicaciones abre la ventana, y "Levantar" hace todo el arranque: crea o
completa los `.env`, construye las imagenes si hace falta, aplica las
migraciones y, si Docker esta apagado, lo arranca.

Como usarlo, que hacer con cada mensaje y como liberar el espacio que
ocupan los volumenes viejos: `scripts/launcher/README.md`. Las decisiones,
en `docs/decisions/0009-lanzador-del-sse.md`.

### A mano

Requisitos: Docker Engine y Docker Compose v2 (`docker compose`, con espacio).

```
cp .env.example .env
cp apps/backend/.env.example apps/backend/.env
cp apps/frontend/.env.example apps/frontend/.env
docker compose up --build
```

Los tres `.env` son obligatorios: el de la raiz alimenta a `docker-compose.yml`
(credenciales de Postgres y puertos publicados) y los de `apps/*` se inyectan
en cada contenedor. Ninguno se versiona (ver `.gitignore`).

- **SSE: http://localhost:5173.** Se usa siempre por aca, tambien para la API:
  el proxy de Vite manda `/api` (REST y WebSocket) al backend, asi que el SPA y
  la API comparten origen y la cookie de sesion viaja sola.
- CAS simulado: http://localhost:8081. El login pasa por aca (ver "Iniciar
  sesion" y "CAS simulado" mas abajo).
- Backend: http://localhost:8000. Solo para las docs interactivas (`/docs`) y
  para `curl`: el login vuelve siempre a `CAS_SERVICE_URL`
  (`http://localhost:5173`) y los WebSocket solo aceptan ese `Origin`.
- Postgres: `localhost:5432` (usuario/base segun el `.env` de la raiz)

Si ya tenias los `.env` de antes de la integracion con CAS, comparalos con
los `.env.example` (`diff apps/backend/.env.example apps/backend/.env`) y
agrega las variables que falten. Las de cada app estan en
`apps/backend/README.md` y `apps/frontend/README.md`.

### Verificacion

```
curl http://localhost:8000/health          # -> {"status":"ok"}
docker compose ps                          # db y backend en estado "healthy"
```

`db` expone un healthcheck con `pg_isready` (`start_period` de 30s para el
primer arranque, que inicializa el cluster) y `backend` uno contra `/health`;
`backend` espera a `db` sano y `frontend` espera a `backend` sano, asi que
`docker compose up` ya respeta el orden de arranque.

Para confirmar la conexion a Postgres desde el backend:

```
docker compose exec backend python -c "from sqlalchemy import text; from app.db.session import engine; print(engine.connect().execute(text('select 1')).scalar())"
```

### Iniciar sesion

1. Entrar a http://localhost:5173/realtime. Sin sesion, el SSE lleva al login
   con la ruta pedida en `?to=` (`/login?to=%2Frealtime`).
2. "Ingresar con cuenta UNC" lleva al mock de CAS (`http://localhost:8081`).
   Elegir uno de los usuarios de prueba.
3. El mock vuelve al backend (`/api/v1/auth/validate`), que abre la sesion y
   redirige a `/realtime`.

"Cerrar sesion" cierra la sesion del SSE y la del mock, y vuelve a `/login`:
el proximo ingreso vuelve a pedir el usuario. Si la sesion se cierra desde
otro lado (logout en otra pestana, Single Logout desde CAS, vencimiento), la
pestana abierta vuelve sola a `/login` con el aviso "Se cerro la sesion" y,
despues de ingresar, a la pantalla en la que estaba.

### CAS simulado (solo desarrollo)

El inicio de sesion es con el Autenticador de la UNC (CAS), que solo acepta
servicios registrados (ver `docs/decisions/0003-autenticacion-con-cas.md`).
Para trabajar en local sin dominio ni alta en PSI, `docker compose up` levanta
`cas-mock` (`infra/cas-mock`), que imita al Autenticador en lo que usa el SSE.
`apps/backend/.env.example` ya apunta a el. **Entrega tickets sin contrasena:
nunca debe formar parte de un despliegue.** Si PSI registra
`http://localhost:5173` en `https://sso.dev.unc.edu.ar`, el mock queda para los
tests y para trabajar sin conexion (ver los comentarios de
`apps/backend/.env.example`).

| Endpoint | Que hace |
|---|---|
| `GET /login?service=...` | Formulario para elegir un usuario de prueba o escribir `_id`, `names` y `lastNames`. Redirige a `service?ticket=ST-...`. Si ya hay sesion simulada (cookie `cas_mock_tgc`), redirige sin mostrar el formulario, como CAS. |
| `GET /p3/proxyValidate`, `GET /p3/serviceValidate` | Validan `ticket` para `service` y responden el XML de CAS 3.0. Cada ticket sirve una vez y vence a los 10 s; un `service` distinto del usado en `/login` da `INVALID_SERVICE`. |
| `GET /logout?service=...` | Cierra la sesion simulada, avisa el Single Logout (si esta habilitado) y redirige a `service`. |

Usuarios de prueba:

| user | `_id` | `names` / `lastNames` |
|---|---|---|
| `mgonzalez` | `64f1a2b3c4d5e6f7a8b9c001` | Maria Jose / Gonzalez (con tildes) |
| `jnunez` | `64f1a2b3c4d5e6f7a8b9c002` | Juan Ignacio / Nunez Pena (con tildes y enie) |
| `lperez` | `64f1a2b3c4d5e6f7a8b9c003` | sin `names` ni `lastNames`: el SSE muestra el `user` |

Configuracion, en el `.env` de la raiz:

- `CAS_MOCK_PORT` (8081): puerto publicado. Dentro de la red de Compose el
  mock sigue en 8081; si se cambia, hay que cambiar tambien `CAS_URL` en
  `apps/backend/.env`.
- `CAS_MOCK_TICKET_TTL_SECONDS` (10): vida de un ticket sin validar. Para
  validar a mano un ticket copiado de la barra del navegador, conviene
  alargarlo (por ejemplo a 300) y recrear el contenedor con
  `docker compose up -d cas-mock` (`docker compose restart` no relee el `.env`).
- `CAS_MOCK_SLO_ENABLED` (true): con `true`, `/logout` hace un `POST` con el
  `logoutRequest` SAML (`<samlp:SessionIndex>ST-...`) por cada ticket emitido
  en la sesion, como el Single Logout real. Como el `service` es una URL del
  navegador, el POST se manda a `http://backend:8000` con el mismo path
  (`SLO_TARGET_BASE` en `docker-compose.yml`).

Prueba con `curl`, sin navegador (el ticket se valida enseguida, antes de los
10 s):

```
SERVICE=http://localhost:5173/api/v1/auth/validate

# Elige el usuario de prueba y se queda con el ticket de la redireccion.
TICKET=$(curl -s -o /dev/null -w '%{redirect_url}' -c /tmp/cas-mock.txt \
  http://localhost:8081/login --data-urlencode "service=$SERVICE" -d preset=mgonzalez \
  | sed 's/.*ticket=//')

# Devuelve la identidad (cas:authenticationSuccess)...
curl -s -G http://localhost:8081/p3/proxyValidate \
  --data-urlencode "service=$SERVICE" --data-urlencode "ticket=$TICKET"
# ...y la segunda vez, INVALID_TICKET.
curl -s -G http://localhost:8081/p3/proxyValidate \
  --data-urlencode "service=$SERVICE" --data-urlencode "ticket=$TICKET"

# Cierra la sesion simulada y dispara el Single Logout.
curl -s -o /dev/null -b /tmp/cas-mock.txt "http://localhost:8081/logout"
docker compose logs cas-mock | grep "Single Logout"
```

En este ejemplo el backend responde el `POST` de Single Logout con un 202: el
ticket se valido a mano y no abrio ninguna sesion en el SSE. Despues de un login
real responde 200, cierra esa sesion y corta sus WebSocket con 1008, y la
pestana abierta vuelve a `/login`. Para verlo en el navegador: iniciar sesion
en http://localhost:5173 y, en otra pestana, abrir
`http://localhost:8081/logout`.

### Sesion de desarrollo para `curl`

`curl` y los scripts no pueden completar el login de CAS, que es una
navegacion con formulario. `scripts/dev/dev_session.py` abre una sesion sin
pasar por CAS (la misma fila en `user_sessions` que crearia un login) e
imprime el valor de la cookie:

```
COOKIE=$(docker compose exec -T backend python /scripts/dev/dev_session.py)
curl -b "sse_session=$COOKIE" http://localhost:8000/api/v1/auth/me

# Otro usuario y otra duracion (por defecto, 8 h).
docker compose exec -T backend python /scripts/dev/dev_session.py --user ana --hours 2

# Cerrarla: despues de esto la cookie ya no sirve (418).
curl -s -o /dev/null -b "sse_session=$COOKIE" http://localhost:8000/api/v1/auth/logout
```

Un request sin sesion recibe 418, no 401 (convencion de los sistemas de la
UNC). Los `POST` necesitan ademas el header `X-Client-Ajax: 1` (defensa CSRF)
y los WebSocket el header `Origin: http://localhost:5173`.

Tests del mock: `docker compose run --rm --no-deps cas-mock pytest`.

### Pasos manuales / troubleshooting

- **`docker: unknown command: docker compose`**: hay Compose v2 standalone pero
  no el plugin del CLI. Enlazarlo una vez:
  `mkdir -p ~/.docker/cli-plugins && ln -s "$(which docker-compose)" ~/.docker/cli-plugins/docker-compose`.
- **Cambios en dependencias**: el codigo se toma por bind mount, pero las
  dependencias viven en la imagen. Tras tocar `apps/backend/pyproject.toml` o
  `apps/frontend/package.json` hay que reconstruir. Las versiones de Python
  estan fijas en `apps/backend/requirements.lock` (y en
  `infra/cas-mock/requirements.lock`): al cambiar `pyproject.toml`, regenerar
  el lock como dice su encabezado. En el frontend, ademas,
  `node_modules` es un volumen anonimo y hay que renovarlo:
  `docker compose up -d --build -V frontend`.
- **Puertos ocupados**: cambiar `POSTGRES_PORT`, `BACKEND_PORT`,
  `FRONTEND_PORT` o `CAS_MOCK_PORT` en el `.env` de la raiz (solo afectan al
  puerto publicado en el host; dentro de la red de Compose los servicios siguen
  en 5432/8000/5173/8081). Si se cambia `CAS_MOCK_PORT`, cambiar tambien
  `CAS_URL` en `apps/backend/.env`. Si se cambia `FRONTEND_PORT`, cambiar
  tambien `CAS_SERVICE_URL`: el login vuelve a esa URL y los WebSocket solo
  aceptan ese origen.
- **Entrar desde otra maquina** (p. ej. un celular en la misma red): los
  puertos se publican solo en `127.0.0.1`. `SSE_BIND_ADDRESS=0.0.0.0` en el
  `.env` de la raiz los abre a toda la red, incluidos la base (con la clave
  de ejemplo), el broker anonimo y el mock de CAS: usarlo solo en una red de
  confianza.
- **Backend fuera de Docker** (venv local, ver `apps/backend/README.md`): en
  `apps/backend/.env` el host de `DATABASE_URL` debe pasar de `db` (nombre del
  servicio en la red de Compose) a `localhost`, y `CAS_INTERNAL_URL` de
  `http://cas-mock:8081` a vacia (se usa `CAS_URL`).
- **Empezar de cero** (borra los datos de Postgres): `docker compose down -v`.

### Desde la terminal

En Linux, `scripts/dev/up.sh` hace lo mismo que "Levantar" del lanzador,
desde la terminal: delega en su nucleo (`python3 -m sse_launcher up`) e
imprime la URL. `-f` sigue los logs y `--build` fuerza la reconstruccion de
las imagenes (`--help` para las opciones). Para bajarlo sin borrar datos:
`python3 -m sse_launcher down` desde `scripts/launcher`, o
`docker compose down`.

Para simular una operacion sin la ventana, desde `scripts/launcher`:

```
python3 -m sse_launcher fpga start --name "Ensayo 1" --operator "Ana"
python3 -m sse_launcher fpga status
python3 -m sse_launcher fpga stop   # la operacion queda en Historicos
```

Publica la senal SERMO con `scripts/mqtt/fpga.py` dentro del contenedor
`backend` y espera a que el SSE abra o cierre la operacion. Solo existe en
desarrollo: en el RA-0 la senal la publica la FPGA.

En Windows, `scripts/dev/up.ps1`, `down.ps1` y `logs.ps1` envuelven estos
comandos.

## Stack confirmado

Backend Python/FastAPI · PostgreSQL · REST + WebSockets · Frontend
React + TypeScript · Inicio de sesion con el Autenticador de la UNC (CAS)
y sesion de servidor (ver `docs/decisions/0003-autenticacion-con-cas.md`) ·
Docker Compose para desarrollo local y para el despliegue de prueba detras
de nginx (ver `infra/nginx/README.md`) · Tests unitarios (pytest / vitest).

Ver `docs/architecture/overview.md` para el detalle de que esta
**confirmado** vs. **asumido**.
