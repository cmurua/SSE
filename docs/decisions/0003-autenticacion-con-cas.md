# ADR 0003 — Inicio de sesion con el Autenticador de la UNC (CAS)

## Estado
Aceptado. Cierra la tarea 1.3 y es la base de las tareas 1.4 a 1.16
(Milestone 1). Reemplaza al ADR 0005.

El plan de implementacion, archivo por archivo, esta en
`docs/plan-integracion-cas.md`.

## Contexto
El SSE arranco con un esquema de autenticacion propio:

- JWT HS256 de acceso y de refresco, guardados en memoria por el frontend
  (tareas 1.1 y 1.2);
- login con usuario y contrasena contra un "modulo externo de credenciales"
  (`domains/auth/adapters/external_api_provider.py`), con el SSO de la UNC
  como integracion futura;
- bloqueo por intentos fallidos (RF03) en la tabla `login_attempts`;
- el WebSocket autenticado con el access token en la URL (ADR 0005).

Ese esquema quedo a medio hacer: `POST /login`, `/refresh` y `/logout`
responden `NotImplementedError`. Mientras tanto se confirmo que el login va
a ser con el **Autenticador de la UNC**, un Apereo CAS, y no hay modulo de
credenciales aparte.

La UNC tiene un patron oficial para integrarse con CAS: los templates
`front-admin` y `api-template` y la libreria `librerias/cas-client` (1.0.2),
que envuelve a `connect-cas2`. Sus rasgos:

- **Quien habla con CAS es el servidor**, nunca el navegador por JS.
- La URL de servicio (`service`) es una ruta del servidor, fija y tomada de
  la configuracion.
- La sesion vive **del lado del servidor** (`express-session`). El
  navegador solo tiene una cookie con el id de sesion y no maneja tokens.
- El SPA pregunta quien esta logueado a un endpoint que lee la sesion.
- Un request AJAX sin sesion recibe **418** (convencion de `connect-cas2`:
  header `x-client-ajax`) y el SPA lo trata como "Se cerro la sesion".
- El logout destruye la sesion y redirige al `/logout` de CAS. CAS puede
  ademas avisar un Single Logout con un `POST` al servicio.
- SPA y servidor comparten origen: en desarrollo, el dev server del front
  hace proxy al servidor.

En los templates el servidor ademas firma un JWT RS256 para llamar a otra
API. En el SSE no aplica: el backend FastAPI es a la vez el cliente de CAS y
la API.

## Decision

**El SSE adopta la arquitectura de CAS de la UNC.** El backend recibe y
valida el ticket, crea una sesion de servidor y la identifica con una
cookie. Se descartan el JWT propio (access + refresh), el login con usuario
y contrasena y el modulo externo de credenciales.

### Protocolo y servidores
- CAS 3.0, configuracion basica (sin `hybridLogin`).
- Endpoints de CAS que se usan: `/login`, `/p3/proxyValidate` (el que usa
  `cas-client`; acepta service tickets) y `/logout`.
- Produccion: `https://autenticar.unc.edu.ar`.
- Desarrollo:
  - `https://sso.dev.unc.edu.ar`, si PSI registra el servicio local;
  - o el CAS simulado de la tarea 1.6 (`infra/cas-mock/`), que nunca forma
    parte de un despliegue.

### Quien puede ingresar
- Toda persona que CAS autentique.
- **No hay roles ni lista propia de usuarios habilitados**: no se crean
  tablas de usuarios, roles ni permisos.

### Identidad
- El identificador es el atributo `_id`. Los atributos de CAS llegan como
  listas (pueden repetirse): se toma el primero.
- Para mostrar el nombre se usan `names` y `lastNames` si vienen; si no, el
  `user` de CAS (el principal).
- No se pide email.

### Mismo origen
- SPA y API se sirven bajo el mismo origen:
  - desarrollo: proxy de Vite para `/api`, incluido el WebSocket;
  - produccion: nginx (tarea 1.14).
- La cookie de sesion es de primera parte. **No hay CORS.**

### Service URL
- Es `{CAS_SERVICE_URL}/api/v1/auth/validate`: una ruta **del backend**.
- Se fija en la configuracion y **nunca se toma del cliente**. Es la misma
  en la redireccion a `/login` y en la validacion; si difieren, CAS rechaza
  el ticket.
- El frontend nunca ve el ticket: no hay pagina de callback en el SPA.

### Flujo

```mermaid
sequenceDiagram
    participant N as Navegador / SPA
    participant B as Backend SSE
    participant C as CAS UNC

    N->>B: GET /api/v1/auth/login?to=/realtime
    Note over B: guarda "to" en la cookie sse_return_to (10 min)
    B-->>N: 302 {CAS_URL}/login?service={CAS_SERVICE_URL}/api/v1/auth/validate
    N->>C: usuario y contrasena (solo en CAS)
    C-->>N: 302 .../api/v1/auth/validate?ticket=ST-...
    N->>B: GET /api/v1/auth/validate?ticket=ST-...
    B->>C: GET /p3/proxyValidate?service=...&ticket=ST-...
    C-->>B: XML authenticationSuccess (user, _id, names, lastNames)
    Note over B: crea la fila en user_sessions
    B-->>N: 302 /realtime + Set-Cookie sse_session
    N->>B: GET /api/v1/auth/me (cookie)
    B-->>N: 200 { id, names, last_names, full_name }
```

1. El navegador navega (no es un `fetch`) a `GET /api/v1/auth/login?to=<ruta>`.
   `to` tiene que ser una ruta interna: empieza con `/`, no con `//` ni con
   `/api/`; si no, se usa `/`.
2. El backend guarda `to` en una cookie corta (`sse_return_to`) y redirige
   a `{CAS_URL}/login?service=…`.
3. CAS autentica a la persona y devuelve al navegador a
   `GET /api/v1/auth/validate?ticket=ST-…`.
4. El backend valida el ticket contra `/p3/proxyValidate`, crea la sesion,
   setea la cookie y redirige a `to`. Si CAS rechaza el ticket redirige a
   `/login?error=cas_rejected`; si CAS no responde, a
   `/login?error=cas_unavailable`.
5. El SPA consulta `GET /api/v1/auth/me` para saber quien es.

### Sesion
- **Del lado del servidor**, en Postgres (tabla `user_sessions`, tarea
  1.7), como `express-session` en los templates.
- Cookie `sse_session`:
  - un id aleatorio opaco (`secrets.token_urlsafe(32)`); la base guarda su
    sha256, asi que una base filtrada no sirve para suplantar a nadie;
  - `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` en produccion;
  - sin `Max-Age`: es una cookie de sesion del navegador, como en los
    templates.
- La sesion guarda tambien el sha256 del service ticket con el que se creo,
  que es la clave con la que CAS pide el Single Logout.
- La expiracion la define el SSE, no CAS:
  - vencimiento absoluto: `SESSION_MAX_HOURS`;
  - vencimiento por inactividad: `SESSION_IDLE_MINUTES`.

  La Milestone 4 (cierre por inactividad) se monta sobre estos campos. El
  ADR 0007 define que cuenta como actividad: a partir de la tarea 4.2 solo
  `POST /auth/activity` actualiza `last_seen_at`, no cualquier request.

### Sin sesion
- REST responde **418** (convencion de `connect-cas2` y `cas-client`). El
  SPA manda `X-Client-Ajax: 1` en cada request y trata el 418 como "Se
  cerro la sesion": vuelve al login.
- El WebSocket cierra con **1008**.

### CSRF
- La cookie es `SameSite=Lax`.
- Todo request que modifica estado (POST, PUT, PATCH, DELETE) exige el
  header `X-Client-Ajax: 1`; sin el, 403. Como no hay CORS, un sitio ajeno
  no puede mandar ese header.
- Excepcion: el `POST /api/v1/auth/validate` del Single Logout, que lo hace
  CAS.

### WebSocket
- El navegador manda la cookie solo en el handshake: no hay token en la URL.
- Se valida el header `Origin` contra el origen de `CAS_SERVICE_URL`. Sin
  ese chequeo, cualquier sitio podria abrir un WebSocket con la cookie de la
  persona (Cross-Site WebSocket Hijacking).
- Sin sesion, sesion vencida o revocada, u origen ajeno: cierre **1008**.
  Una sesion que vence o se cierra con la conexion abierta tambien la corta
  con 1008.
- Desaparecen el token en la URL y el cierre `4401`. El ADR 0005 queda
  reemplazado por este.

### Logout
- Navegacion a `GET /api/v1/auth/logout`: borra la sesion (es idempotente),
  borra la cookie y redirige a
  `{CAS_URL}/logout?service={CAS_SERVICE_URL}/login`.
- Se cierra tambien la sesion de CAS, y no solo la del SSE, porque las PCs
  del laboratorio son compartidas: la persona siguiente no tiene que entrar
  con la cuenta de la anterior.

### Single Logout
- CAS hace `POST /api/v1/auth/validate` con un campo `logoutRequest` (SAML)
  que trae el ticket en `<samlp:SessionIndex>ST-…</samlp:SessionIndex>`.
- El SSE borra la sesion creada con ese ticket y cierra sus WebSocket.
- Solo es posible porque la sesion vive en el servidor.

### RF03 (bloqueo por intentos fallidos)
Queda a cargo de CAS: el SSE nunca recibe la contrasena, asi que no puede
contar intentos. Se eliminan las tablas `login_attempts` (tarea 1.4) y
`refresh_tokens` (tarea 1.7).

### Configuracion
Variables nuevas del backend (nombres alineados con los templates):

| Variable | Default | Uso |
|---|---|---|
| `CAS_URL` | `https://autenticar.unc.edu.ar` | Base de CAS para el navegador (`/login`, `/logout`). |
| `CAS_INTERNAL_URL` | vacia: usa `CAS_URL` | Base de CAS para el backend (validacion). En Docker con el mock: `http://cas-mock:8081`. |
| `CAS_SERVICE_URL` | obligatoria | Origen publico del SSE, sin barra final. |
| `CAS_TIMEOUT_SECONDS` | `5` | Timeout de la validacion. |
| `CAS_SLO_ENABLED` | `true` | Atiende el `POST` de Single Logout. |
| `SESSION_COOKIE_NAME` | `sse_session` | |
| `SESSION_COOKIE_SECURE` | `true` | `false` solo en desarrollo por HTTP. |
| `SESSION_IDLE_MINUTES` | `60` | Inactividad maxima. Pasa a `5` en la tarea 4.2 (ADR 0007). |
| `SESSION_MAX_HOURS` | `12` | Vida maxima de una sesion. |

Se eliminan:

- `JWT_*`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS`;
- `EXTERNAL_AUTH_API_URL`, `LOGIN_MAX_FAILED_ATTEMPTS`,
  `LOGIN_LOCKOUT_MINUTES`;
- `CORS_ORIGINS`.

## Alternativas descartadas

**Mantener el JWT propio (access + refresh) en el navegador.**
- Los tokens quedan al alcance de JS: un XSS los puede leer y mandar afuera.
  La cookie `HttpOnly` no.
- No permite un Single Logout limpio: un JWT emitido sigue valiendo hasta su
  `exp`, y revocarlo exige una lista de revocados, que es una sesion de
  servidor por otro camino.
- Se aparta del patron de la UNC, que es el que conoce PSI y el que siguen
  los demas sistemas.

**Recibir el ticket en una pagina de callback del frontend** y que el SPA
se lo pase al backend. El ticket pasaria por JS y por el historial del
navegador, y la URL de servicio quedaria del lado del cliente. Con la ruta
del backend, el ticket va de CAS al servidor sin que el SPA lo toque.

**Roles y lista propia de usuarios habilitados.** Decision del equipo: todas
las personas tienen el mismo privilegio, como ya decia
`docs/architecture/overview.md`. CAS ya decide quien es miembro de la UNC.

## Consecuencias

- Todo endpoint protegido sigue declarando `user: CurrentUser`; lo que
  cambia es como se resuelve (cookie en lugar de `Authorization: Bearer`).
  La identidad para auditoria pasa de `username` al `_id` de CAS.
- El frontend no guarda tokens ni renueva nada: un 418 o un cierre 1008
  lo mandan al login.
- El login completo exige un servicio registrado en CAS. En local se usa el
  mock de la tarea 1.6; contra el Autenticador real hacen falta dominio y
  HTTPS (tarea 1.14) y el alta en PSI (tarea 1.15).
- `/api/v1/auth/validate` tiene que ser alcanzable desde
  `autenticar.unc.edu.ar` para que llegue el Single Logout.
- El ticket viaja en la URL de `/auth/validate`: se enmascara en el log de
  uvicorn y en el de nginx.
- El registro de WebSocket por sesion vive en memoria del proceso. Vale
  porque el backend corre con un solo worker (ver
  `docs/architecture/overview.md`, "Riesgos").
- Mientras se implementan las tareas 1.4 a 1.13 conviven en el repo el
  codigo viejo (JWT) y documentos que lo describen. Esos documentos llevan
  una nota que remite a este ADR y se reescriben o eliminan en la tarea
  indicada:
  - `apps/frontend/README.md` (tarea 1.13).

### Pendiente de confirmar con PSI
Se pregunta en la tarea 1.15 y se anota abajo:

1. Si CAS entrega `names` y `lastNames` por defecto (los templates no los
   leen de CAS: los buscan en otro sistema). Si no vienen, el SSE muestra el
   `user` de CAS.
2. Si el Single Logout esta habilitado hacia el servicio.
3. Si `/logout` respeta el parametro `service`, es decir, si redirige de
   vuelta al SSE.
4. Si se puede registrar `http://localhost:5173` en
   `https://sso.dev.unc.edu.ar` para desarrollo.
5. Cuanto dura la sesion de CAS.

## Registro

<!-- Lo completa la tarea 1.15. -->

- Ticket de PSI:
- `serviceId` aprobado:
- Respuestas de PSI:
