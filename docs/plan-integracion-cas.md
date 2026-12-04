# Plan de integración del SSE con CAS (Autenticador de la UNC)

> **Destinatario:** el agente (IA o persona) que va a implementar estos
> cambios. Este documento es autocontenido: describe el estado actual, la
> arquitectura destino y, archivo por archivo, qué cambiar y cómo.
>
> **Prioridad:** este documento **reemplaza** lo que digan los issues de la
> Milestone 1 (tareas 1.3 a 1.13 de `cmurua/SSE`) cuando se contradigan. Esos
> issues se escribieron para un esquema de JWT + refresh token que **se
> descarta**.

---

## 0. Reglas para quien implemente

1. **Commits sin atribución a IA.** Ningún commit ni PR puede llevar
   `Co-Authored-By: Claude`, "Generated with Claude Code" ni menciones a
   Claude o Anthropic. Es un proyecto de tesis: la autoría es del equipo.
2. **Sin roles y sin lista propia de usuarios.** Puede ingresar **toda persona
   que CAS autentique**. No crear tablas de usuarios, roles, permisos ni
   `canLogin`. No portar las pantallas de "Seleccionar rol", "Permiso
   denegado" ni "No autorizado" de los templates.
3. **La arquitectura se adapta a la de CAS de la UNC** (la que usan los
   templates `front-admin` y `api-template` y la librería
   `librerias/cas-client`). Todo lo que la contradiga se elimina, aunque hoy
   funcione y tenga tests (JWT, refresh tokens, token en la URL del
   WebSocket, sesión de desarrollo por variable de entorno).
4. Mantener el estilo del repo: comentarios en español que explican el
   *por qué*, tests unitarios (pytest / vitest), migraciones Alembic con
   `downgrade`, `ruff` y `eslint` sin errores.
5. Trabajar por fases (sección 9) y dejar cada fase con los tests en verde.

---

## 1. Referencia: cómo funciona CAS en la UNC

Se analizaron `unc/templates-desarrollo/front-admin`,
`unc/templates-desarrollo/api-template` y `librerias/cas-client` (1.0.2), que
envuelve a `connect-cas2`. El patrón oficial es este:

| Aspecto | Cómo lo hace la UNC |
|---|---|
| Quién habla con CAS | **El servidor**, nunca el navegador por JS. |
| URL de servicio (`service`) | Una ruta **del servidor**: `{CAS_SERVICE_URL}/validate`. Es fija y viene de la configuración. |
| Login | El navegador navega a `/login?to=<ruta>`. Sin sesión, el servidor redirige a `{CAS_URL}/login?service=…`. CAS vuelve a `/validate?ticket=ST-…`. |
| Validación del ticket | El servidor llama a `{CAS_URL}/p3/proxyValidate?service=…&ticket=…` (CAS 3.0) y parsea la respuesta XML. |
| Sesión | **Del lado del servidor** (`express-session`): cookie con un id de sesión. Los datos de CAS quedan en `session.cas = { user, st, attributes }`. El navegador **no maneja tokens**. |
| Identidad | `attributes._id[0]`: los atributos llegan como **listas**. |
| Saber quién está logueado | El SPA consulta un endpoint (`/userInfo`) que lee la sesión. |
| Request AJAX sin sesión | Responde **418** (convención de `connect-cas2`: opción `fromAjax`, header `x-client-ajax`). El SPA manda `x-client-ajax: 1` en cada request y trata el 418 como "Se cerró la sesión". |
| Logout | Navegación a `/logout`: destruye la sesión y redirige a `{CAS_URL}/logout?service=…`. |
| Single Logout (SLO) | CAS hace `POST /validate` con un `logoutRequest` (SAML) que trae el ticket (`<samlp:SessionIndex>ST-…</samlp:SessionIndex>`). El servidor busca la sesión creada con ese ticket y la destruye. **Requiere sesiones del lado del servidor.** |
| Mismo origen | El servidor sirve el build del SPA y la API bajo el mismo dominio. En desarrollo, el dev server del front hace proxy al servidor. |
| Servidores CAS | Producción: `https://autenticar.unc.edu.ar`. Desarrollo: `https://sso.dev.unc.edu.ar` (aparece en `front-admin/dotenvs/.env.example` con un service `http://0.0.0.0:8000`). **Verificar con PSI** si el de desarrollo acepta `http://localhost`. Desde fuera de la red UNC no respondió. |

En los templates, el servidor además firma un JWT RS256 para llamar a otra
API. En el SSE **no aplica**: el backend FastAPI es a la vez el "servidor
CAS-cliente" y la API. No hay un segundo servicio.

---

## 2. Estado actual del SSE (lo que hay que cambiar)

El repo es un monorepo con:

- `apps/backend`: FastAPI con dominios.
- `apps/frontend`: React, TypeScript y Vite.
- Docker Compose: Postgres, Mosquitto, backend y frontend.

La autenticación actual es **JWT propio** (access + refresh) y **está a medio
hacer**:

**Backend**

- `app/core/security.py`: emite y valida JWT HS256 (`create_access_token`,
  `create_refresh_token`, `decode_*`).
- `app/core/exceptions.py`: jerarquía `TokenError`, `ExpiredTokenError`,
  `InvalidTokenError` y `WrongTokenTypeError`, más `InvalidCredentialsError` y
  `AccountLockedError`.
- `app/domains/auth/`:
  - `router.py`: `POST /login`, `/refresh` y `/logout` con
    `NotImplementedError`, y `GET /me` funcionando.
  - `service.py` y `repository.py` (stubs).
  - `models.py`: tablas `refresh_tokens` y `login_attempts`.
  - `schemas.py`: `LoginRequest`, `TokenResponse`, `RefreshRequest` y
    `AuthenticatedUser(username)`.
  - `dependencies.py`: `get_current_user` lee `Authorization: Bearer` y
    define el alias `CurrentUser`.
  - `adapters/`: `CredentialsProvider`, `external_api_provider.py`,
    `mock_provider.py` y `sso/README.md`.
- `app/websocket/dependencies.py`: `get_current_user_ws` lee el token del
  query param `access_token` o del header, y programa un cierre `4401` al
  vencer.
- `app/websocket/events.py`: `WSCloseCode` con `1008`, `1013`, `4401` y
  `4409`.
- `app/config/logging.py`: enmascara `access_token` en los logs de uvicorn.
- `app/config/settings.py`: `jwt_*`, `access_token_expire_minutes`,
  `refresh_token_expire_days`, `external_auth_api_url`, `cors_origins` y
  `login_*`.
- `app/main.py`: `CORSMiddleware` con `allow_credentials` y la redacción de
  `access_token`.
- Usos de la identidad: `historicals/router.py` y `exports/router.py` usan
  `user.username` para la auditoría.
- Migración inicial `7004761949fd`: crea `refresh_tokens` y `login_attempts`.
  El **head actual es `c4e8a1f05b37`**.
- Tests que dependen del JWT:
  - `tests/domains/auth/test_security.py`
  - `tests/domains/auth/test_dependencies.py`
  - `tests/domains/auth/test_service.py`
  - `tests/websocket/test_dependencies.py`
  - `tests/config/test_logging.py`
  - `tests/domains/{historicals,reactor_data,reactor_state,realtime}/test_router.py`,
    que tienen un helper `auth()` con `create_access_token` y URLs WS con
    `?access_token=`.
  - `tests/conftest.py`

**Frontend**

- `src/services/api/httpClient.ts`:
  - tokens en memoria (`setSessionTokens`, `getAccessToken`);
  - renovación ante un 401 con single-flight (`refreshAccessToken`);
  - `forceLogout`, `subscribeToSession` y `setOnAuthFailure`.
- `src/services/api/devSession.ts`, que se llama desde `src/main.tsx`: sesión
  de desarrollo con `VITE_DEV_ACCESS_TOKEN`.
- `src/services/websocket/wsClient.ts` y `topics.ts`:
  - token en la URL (`WS_ACCESS_TOKEN_PARAM`);
  - ante `4401` renueva y reconecta;
  - ante `1008` hace `forceLogout`.
- `src/features/realtime/hooks/useReactorState.ts`: usa `getAccessToken` y
  `subscribeToSession`.
- `src/app/providers/AuthProvider.tsx` y `authContext.ts`: `login(username,
  password)` lanza un TODO.
- `src/features/auth/`: `LoginPage.tsx` (TODO vacío), `authApi.ts` (login,
  refresh y logout con cuerpo JSON) y `types.ts`.
- `src/app/routes.tsx`: no hay rutas protegidas.
- `src/app/AppShell.tsx`: muestra `user.username` y el logout navega a
  `/login`.
- `vite.config.ts`: **sin proxy**. El front llama a
  `VITE_API_BASE_URL=http://localhost:8000/api/v1` (otro origen).
- Tests que dependen de esto:
  - `httpClient.test.ts`
  - `wsClient.test.ts`
  - `useReactorState.test.ts`
  - `useRealtimeSocket.test.ts`
  - `LoginPage.test.tsx`

**Scripts, infra y docs**

- Scripts:
  - `scripts/dev/access_token.py` emite un JWT de desarrollo;
  - `scripts/perf/realtime_latency.py` usa `create_access_token` y
    `?access_token=`.
- Infra: `infra/nginx/README.md` es un placeholder; no hay mock de CAS.
- Docs:
  - `docs/decisions/0005-autenticacion-websocket.md` se basa en el token en
    la URL;
  - `docs/architecture/websocket-protocol.md`;
  - `docs/architecture/overview.md`, que dice "Auth JWT propio";
  - `docs/architecture/data-model.md`, con `refresh_tokens` y
    `login_attempts`;
  - `docs/api/README.md` y `README.md`.

---

## 3. Arquitectura destino

```
Navegador ── GET /api/v1/auth/login?to=/realtime ──▶ Backend
          ◀─ 302 {CAS_URL}/login?service={CAS_SERVICE_URL}/api/v1/auth/validate
Navegador ── usuario y contraseña ──▶ CAS UNC
          ◀─ 302 {CAS_SERVICE_URL}/api/v1/auth/validate?ticket=ST-…
Navegador ── GET /api/v1/auth/validate?ticket=ST-… ──▶ Backend
                       Backend ── GET {CAS_INTERNAL_URL}/p3/proxyValidate?service=…&ticket=… ──▶ CAS
                       Backend ◀─ XML authenticationSuccess (_id, names, lastNames)
                       Backend: crea fila en user_sessions y setea la cookie sse_session
          ◀─ 302 /realtime
SPA ── GET /api/v1/auth/me (cookie) ──▶ 200 { id, names, last_names, full_name }
SPA ── REST /api/v1/... (cookie + x-client-ajax: 1) ──▶ 200 | 418 si no hay sesión
SPA ── WS /api/v1/realtime/ws (cookie + Origin) ──▶ aceptada | cierre 1008 si no hay sesión
Navegador ── GET /api/v1/auth/logout ──▶ Backend borra la sesión
          ◀─ 302 {CAS_URL}/logout?service={CAS_SERVICE_URL}/login
CAS ── POST /api/v1/auth/validate (logoutRequest, SLO) ──▶ Backend borra la sesión de ese ST
```

Decisiones:

1. **Mismo origen siempre.** SPA y API se sirven bajo el mismo origen:
   - en desarrollo, con el proxy de Vite (`/api`, incluido WebSocket);
   - en producción, con nginx.
   
   La cookie de sesión es de primera parte y desaparece CORS.
2. **Sesión del lado del servidor** en Postgres (tabla `user_sessions`).
   - La cookie `sse_session` lleva un id aleatorio opaco y la base guarda su
     hash.
   - Es lo que permite el logout efectivo, el SLO y cortar WebSockets al
     cerrar la sesión.
3. **El ticket lo recibe y valida el backend.** El SPA nunca ve el ticket ni
   un token, y no hay página de callback en el frontend.
4. **Convención UNC para "sin sesión":** HTTP **418** en REST y cierre
   **1008** en WebSocket.
5. **CSRF:**
   - la cookie es `SameSite=Lax`;
   - todo request que modifica estado (POST, PUT, PATCH, DELETE) debe traer
     el header `X-Client-Ajax: 1`. Sin CORS, un sitio ajeno no puede
     mandarlo; con eso alcanza.
   - Excepción: el POST de SLO que hace CAS.
6. **WebSocket:**
   - el navegador manda la cookie sola en el handshake;
   - para evitar Cross-Site WebSocket Hijacking se valida el header `Origin`
     contra el origen de `CAS_SERVICE_URL`.
7. **Identidad:** `_id` de CAS. Se usan `names` y `lastNames` si vienen; si
   no, se usa `user` (el principal de CAS). No se pide email.
8. **Expiración:** la define el SSE, no CAS.
   - Vencimiento absoluto: `SESSION_MAX_HOURS`.
   - Vencimiento por inactividad: `SESSION_IDLE_MINUTES`.
   - Las tareas 4.1 a 4.4 (aviso y política de inactividad) se montan sobre
     estos campos.

---

## 4. Configuración

### 4.1 Backend: `apps/backend/app/config/settings.py` y `apps/backend/.env.example`

**Eliminar:** `jwt_secret`, `jwt_algorithm`, `access_token_expire_minutes`,
`refresh_token_expire_days`, `external_auth_api_url`, `cors_origins` (y su
validator `_split_cors_origins`), `login_max_failed_attempts` y
`login_lockout_minutes`. Hacer lo mismo en `.env.example` (incluido el bloque
que explica cómo generar `JWT_SECRET`).

**Agregar** (nombres alineados con los templates de la UNC):

| Variable | Tipo / default | Uso |
|---|---|---|
| `CAS_URL` | `str`, default `https://autenticar.unc.edu.ar` | Base de CAS **para el navegador** (redirecciones a `/login` y `/logout`). |
| `CAS_INTERNAL_URL` | `str \| None`, default `None` | Base de CAS **para el backend** (validación). Si es `None`, se usa `CAS_URL`. En Docker con el mock: `http://cas-mock:8081`. |
| `CAS_SERVICE_URL` | `str`, obligatoria | Origen público del SSE, sin barra final. Dev: `http://localhost:5173`. Prod: `https://<dominio>`. |
| `CAS_TIMEOUT_SECONDS` | `float`, default `5` | Timeout de la validación. |
| `CAS_SLO_ENABLED` | `bool`, default `true` | Atiende el `POST` de Single Logout. |
| `SESSION_COOKIE_NAME` | `str`, default `sse_session` | |
| `SESSION_COOKIE_SECURE` | `bool`, default `true` | `false` solo en desarrollo HTTP. |
| `SESSION_IDLE_MINUTES` | `int`, default `60` | Inactividad máxima. |
| `SESSION_MAX_HOURS` | `int`, default `12` | Vida máxima de una sesión. |

Agregar dos propiedades derivadas:

- `cas_validate_url` → `f"{cas_service_url}/api/v1/auth/validate"`. Es la URL
  de servicio, la misma en `/login` y en la validación.
- `allowed_origin` → el origen (`scheme://host[:port]`) de `cas_service_url`.

`.env.example` de desarrollo:

```
CAS_URL=http://localhost:8081
CAS_INTERNAL_URL=http://cas-mock:8081
CAS_SERVICE_URL=http://localhost:5173
SESSION_COOKIE_SECURE=false
```

Documentar en comentarios cómo apuntar al CAS de desarrollo de la UNC
(`https://sso.dev.unc.edu.ar`, si PSI registra `http://localhost:5173`) y al
de producción.

### 4.2 Frontend: `apps/frontend/.env.example` y `vite.config.ts`

- `VITE_API_BASE_URL=/api/v1` (relativa: mismo origen).
- Eliminar `VITE_WS_BASE_URL`. La base WS se deriva de `window.location`:
  `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/v1`.
- Eliminar `VITE_DEV_ACCESS_TOKEN` y su bloque de comentarios.
- Agregar `API_PROXY_TARGET=http://backend:8000`. No lleva prefijo `VITE_`
  porque solo la lee `vite.config.ts`, no el bundle.
- En `vite.config.ts`:

```ts
server: {
  host: true, port: 5173, strictPort: true,
  proxy: {
    "/api": {
      target: process.env.API_PROXY_TARGET ?? "http://localhost:8000",
      ws: true,
      // changeOrigin en false: el backend tiene que ver el Host y el Origin
      // reales del navegador (chequeo de Origin del WebSocket).
      changeOrigin: false,
    },
  },
},
```

### 4.3 `docker-compose.yml` y `.env` de la raíz

- Servicio nuevo `cas-mock` (sección 7.1), publicado en
  `${CAS_MOCK_PORT:-8081}`, **solo desarrollo**.
- `backend` depende de `cas-mock` (service_started).
- Quitar de la documentación del README que el backend se usa directo en
  `http://localhost:8000` para el front. El front se usa **siempre** por
  `http://localhost:5173`; el 8000 queda para `/docs` y `curl`.

---

## 5. Backend: cambios archivo por archivo

### 5.1 Borrar

- `app/core/security.py`, completo.
- `app/domains/auth/adapters/`, completo (`base.py`,
  `external_api_provider.py`, `mock_provider.py`, `sso/`).
- `pyproject.toml`: sacar `pyjwt`. Agregar `defusedxml>=0.7` para parsear el
  XML de CAS de forma segura.
- `app/core/exceptions.py`: quitar `InvalidCredentialsError`,
  `AccountLockedError` y toda la jerarquía `TokenError`. Agregar:
  - `CasUnavailableError(DomainError)`: CAS no respondió, timeout, 5xx o XML
    malformado.
  - `SessionRequiredError(DomainError)`: no hay sesión, venció o fue
    revocada.
- `tests/domains/auth/test_security.py`.

### 5.2 Modelo y migración: `app/domains/auth/models.py`

Reemplazar `RefreshToken` y `LoginAttempt` por:

```python
class UserSession(Base):
    __tablename__ = "user_sessions"

    # sha256 (hex) del valor de la cookie. Si la base se filtra, no sirve
    # para suplantar a nadie.
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String, index=True)        # _id de CAS
    cas_user: Mapped[str] = mapped_column(String)                   # <cas:user>
    names: Mapped[str | None] = mapped_column(String, nullable=True)
    last_names: Mapped[str | None] = mapped_column(String, nullable=True)
    # sha256 del service ticket con el que se creó la sesión: es la clave
    # con la que CAS pide el Single Logout.
    service_ticket_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    ip_address: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
```

Migración nueva, con `down_revision = "c4e8a1f05b37"`, mensaje "sesiones de
servidor para CAS":

- `upgrade`: `drop_table("login_attempts")`, `drop_table("refresh_tokens")`
  (con sus índices) y `create_table("user_sessions", …)` con sus índices.
- `downgrade`: lo inverso. Recrear las dos tablas **exactamente** como en
  `7004761949fd`.

### 5.3 Validador de tickets: `app/domains/auth/cas/` (paquete nuevo)

- `schemas.py`:
  - `CasIdentity(BaseModel)`: `user_id: str`, `cas_user: str`,
    `names: str | None`, `last_names: str | None` y la propiedad `full_name`
    (`"names last_names"` o `cas_user` si faltan).
- `validator.py`:
  - `TicketValidator` (Protocol):
    `async def validate(self, ticket: str) -> CasIdentity | None`.
  - `CasTicketValidator(settings, client: httpx.AsyncClient | None = None)`:
    - Si el ticket está vacío o no empieza con `ST-` → `None`, sin llamar a
      CAS.
    - `GET {cas_internal_url or cas_url}/p3/proxyValidate`, con params
      `service=settings.cas_validate_url` y `ticket` y timeout
      `cas_timeout_seconds`. Se usa `proxyValidate` como `cas-client`;
      acepta service tickets.
    - Parsear con `defusedxml.ElementTree`, namespace
      `http://www.yale.edu/tp/cas`:
      - `cas:authenticationSuccess` → `cas:user` y `cas:attributes`. Cada
        atributo puede aparecer **repetido** (multivaluado): tomar el
        primero.
      - `cas:authenticationFailure` (atributo `code`: `INVALID_TICKET`,
        `INVALID_SERVICE`, etc.) → `None`, y loguear el `code` en `info`.
    - Timeout, error de red, status ≠ 200 o XML inválido →
      `CasUnavailableError`.
    - Éxito sin `_id` → `CasUnavailableError`, logueado como error de
      configuración.
    - **Nunca loguear el ticket completo** (como mucho los primeros 8
      caracteres).
  - `FakeTicketValidator(mapping: dict[str, CasIdentity])` para tests: cada
    ticket sirve una vez; un ticket ausente → `None`; un ticket mapeado a
    una excepción la lanza.
  - `parse_logout_request(body: str) -> str | None`: recibe el valor de
    `logoutRequest` y devuelve el `SessionIndex` (el ST), con defusedxml.

### 5.4 Repositorio y servicio de sesiones

`app/domains/auth/repository.py` → `SessionRepository(db)` con:

- `create(...)`
- `get(session_hash)`
- `touch(session_hash, now)`
- `delete(session_hash)`
- `delete_by_ticket_hash(ticket_hash) -> UserSession | None`
- `purge_expired(now)`

`app/domains/auth/service.py` → `AuthService(validator, sessions, audit,
settings)`:

- `async login_with_ticket(ticket, ip) -> tuple[str, UserSession]`:
  - valida el ticket;
  - si es `None`, audita el fallo (`invalid_ticket`) y lanza
    `SessionRequiredError`;
  - si es `CasUnavailableError`, audita el fallo (`cas_unavailable`) y la
    relanza;
  - en éxito:
    - genera `raw = secrets.token_urlsafe(32)`;
    - crea la fila con `id = sha256(raw)`,
      `expires_at = now + SESSION_MAX_HOURS` y
      `service_ticket_hash = sha256(ticket)`;
    - llama a `purge_expired`;
    - audita el éxito;
    - devuelve `raw`.
- `resolve(raw, now) -> AuthenticatedUser`:
  - busca por hash;
  - si no existe, si `now >= expires_at` o si
    `now - last_seen_at > SESSION_IDLE_MINUTES`, borra la fila y lanza
    `SessionRequiredError`;
  - actualiza `last_seen_at` **solo si pasó más de 60 s** desde la última
    vez, para no escribir en cada request.
- `logout(raw, ip)`: borra la sesión si existe (idempotente), audita
  `logout` y pide al registro de WebSockets que cierre las conexiones de esa
  sesión (5.8).
- `single_logout(logout_request_body)`:
  - extrae el ST, busca y borra por `sha256(ST)`;
  - audita `slo`;
  - cierra los WebSockets de esa sesión.

### 5.5 Schemas: `app/domains/auth/schemas.py`

- Eliminar `LoginRequest`, `TokenResponse` y `RefreshRequest`.
- `AuthenticatedUser`: `session_id: str` (hash, **excluido** de la
  serialización), `id: str`, `names: str | None`, `last_names: str | None` y
  `full_name: str`.
- `MeResponse`: `id`, `names`, `last_names` y `full_name`.

### 5.6 Dependencies: `app/domains/auth/dependencies.py`

- Composition root:
  - `get_ticket_validator()` devuelve `CasTicketValidator(get_settings())`;
    se reemplaza en tests con `app.dependency_overrides`;
  - `get_auth_service(...)`.
- `get_current_user(request, service) -> AuthenticatedUser`:
  - lee la cookie `SESSION_COOKIE_NAME`;
  - si falta o `service.resolve` lanza `SessionRequiredError`, devuelve
    `HTTPException(418, detail="Sesión inexistente o vencida")`.
- `CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]`.
  Mantener el alias y su nombre para que los routers de dominio no cambien
  la firma.
- Middleware o dependency de CSRF (`require_ajax_header`): en métodos
  distintos de GET, HEAD y OPTIONS exige `X-Client-Ajax: 1`. Si falta,
  responde 403.
  - Aplicarlo a todo `/api/v1` **excepto** `POST /api/v1/auth/validate`
    (SLO).
  - Implementarlo como middleware en `main.py` con esa excepción explícita.

### 5.7 Router: `app/domains/auth/router.py`

Todos bajo `/api/v1/auth`:

| Método y ruta | Sesión | Comportamiento |
|---|---|---|
| `GET /login?to=<ruta>` | No | Sanea `to`: debe empezar con `/`, no con `//` ni con `/api/`; si no, `/`. Si ya hay sesión válida → 302 a `to`. Si no → guarda `to` en la cookie `sse_return_to` (HttpOnly, SameSite=Lax, `Path=/api/v1/auth`, `Max-Age=600`, Secure según config) y responde 302 a `{CAS_URL}/login?service=<cas_validate_url URL-encoded>`. |
| `GET /validate?ticket=…` | No | `login_with_ticket`. En éxito: setea `sse_session` (HttpOnly, SameSite=Lax, `Path=/`, Secure según config, **sin Max-Age**: cookie de sesión del navegador como en los templates), borra cualquier sesión previa de la cookie entrante, borra `sse_return_to` y responde 302 a ese `to` o a `/`. Ticket rechazado → 302 `/login?error=cas_rejected`. CAS caído → 302 `/login?error=cas_unavailable`. Sin `ticket` → 302 `/login`. |
| `POST /validate` | No | SLO. Leer el cuerpo crudo (`await request.body()`), `urllib.parse.parse_qs`, campo `logoutRequest`. Si `CAS_SLO_ENABLED` es falso o no hay `SessionIndex` → 202. Si se borró una sesión → 200. **Sin** chequeo CSRF. |
| `GET /me` | Sí | `MeResponse`. 418 si no hay sesión. |
| `GET /logout` | No | `logout` (idempotente), borra la cookie y responde 302 a `{CAS_URL}/logout?service=<{CAS_SERVICE_URL}/login URL-encoded>`. Es una **navegación**, no un fetch. |

Eliminar `POST /login`, `POST /refresh` y `POST /logout`.

### 5.8 WebSocket

`app/websocket/dependencies.py` (reescribir):

- `get_current_user_ws(websocket)`:
  1. Si `websocket.headers.get("origin") != settings.allowed_origin` → cierre
     `1008` ("Origen no permitido").
  2. Leer la cookie de `websocket.cookies`. Si falta o `resolve` falla →
     cierre `1008` ("Sesión inexistente o vencida").
  3. Registrar el websocket en un registro en memoria
     `session_id → set[WebSocket]` (módulo nuevo `app/websocket/sessions.py`).
     Vale porque el backend corre con un solo worker (ver
     `overview.md`, "Riesgos").
  4. Vigilante: tarea que duerme hasta el próximo vencimiento posible
     (`min(expires_at, last_seen_at + idle)`), vuelve a consultar la sesión
     (la actividad REST pudo extenderla) y, si venció, cierra con `1008`.
  5. En el `finally`: cancelar el vigilante y desregistrar.
- `close_session_sockets(session_id)` en `sessions.py`: cierra con `1008` las
  conexiones de esa sesión. Lo llaman `logout` y `single_logout`.
- Eliminar `ACCESS_TOKEN_QUERY_PARAM`, `_extract_token` y
  `_close_when_expired`.

`app/websocket/events.py`:

- Eliminar `TOKEN_EXPIRED = 4401`.
- Redocumentar `POLICY_VIOLATION = 1008`: "sin sesión, sesión vencida o
  revocada, u origen no permitido: volver al login".

### 5.9 Resto del backend

- `app/main.py`:
  - eliminar `CORSMiddleware` y el import de `ACCESS_TOKEN_QUERY_PARAM`;
  - `configure_logging(settings.log_level, redact_query_params=["ticket"])`,
    porque el ticket viaja en la URL de `/auth/validate`;
  - registrar el middleware CSRF (5.6).
- `app/config/logging.py`: actualizar el comentario de
  `RedactQueryParamsFilter` (ahora existe por el `ticket`).
- `app/domains/historicals/router.py` y `app/domains/exports/router.py`:
  `user.username` → `user.id`.
- `app/domains/audit/service.py`: implementar
  `log_access(user, ip, successful, detail)` y `log_logout(user, ip,
  action="logout"|"slo")`.
  - Acciones: `login`, `logout` y `slo`.
  - En los fallos, `user=None` y `detail` igual a `invalid_ticket` o
    `cas_unavailable`.
  - Nunca guardar tickets ni ids de sesión.
  - Si la escritura de auditoría falla, loguear y **no** bloquear el login.
- Comentarios de cabecera: actualizar `api/v1/router.py` y `auth/*.py`, que
  hablan de access token y proveedores de credenciales.

### 5.10 Tests del backend

- `tests/conftest.py`: fixture `session_cookie(user_id="jperez")` que crea
  una fila en `user_sessions` (o mockea `AuthService.resolve`) y devuelve
  `{"sse_session": raw}`. Fixture de headers con `X-Client-Ajax: 1`.
- Routers de dominio (`historicals`, `reactor_data`, `reactor_state`,
  `realtime`):
  - reemplazar el helper `auth()` por la cookie;
  - "sin token devuelve 401" → "sin sesión devuelve 418";
  - borrar "un refresh token no alcanza";
  - en WS, la cookie y `Origin` como headers del `TestClient`.
- `tests/websocket/test_dependencies.py`, reescribir:
  - sin cookie → 1008;
  - origen ajeno → 1008;
  - sesión válida → acepta;
  - `close_session_sockets` → 1008;
  - vencimiento con la conexión abierta → 1008.
- `tests/domains/auth/`, nuevos:
  - `test_cas_validator.py` con `httpx.MockTransport`:
    - éxito;
    - atributos repetidos;
    - sin `names`;
    - `INVALID_TICKET`;
    - ticket sin `ST-`;
    - timeout;
    - 500;
    - XML malformado;
    - sin `_id`;
    - que el `service` enviado sea `cas_validate_url`;
    - `parse_logout_request`.
  - `test_router.py`:
    - `/login` redirige a CAS con el service exacto y guarda `to`;
    - `to` externo (`//evil`, `https://…`) → `/`;
    - `/validate` en éxito setea la cookie con sus atributos y redirige a
      `to`;
    - rechazo → `/login?error=cas_rejected`;
    - caída → `/login?error=cas_unavailable`;
    - `/me` con y sin sesión;
    - `/logout` borra la sesión y redirige a CAS;
    - SLO borra la sesión del ticket;
    - POST sin `X-Client-Ajax` → 403.
  - `test_service.py`:
    - vencimiento absoluto;
    - inactividad;
    - `touch` limitado a uno cada 60 s;
    - `purge_expired`.
  - `test_dependencies.py`: 418 con detalle.
- `tests/config/test_logging.py`: usar `ticket` en lugar de `access_token`.

---

## 6. Frontend: cambios archivo por archivo

### 6.1 Borrar

- `src/services/api/devSession.ts` y su llamada en `src/main.tsx`.
- En `httpClient.ts`:
  - `SessionTokens`, `setSessionTokens`, `getAccessToken`;
  - `refreshAccessToken`, `requestNewAccessToken`, `refreshInFlight`;
  - `NO_REFRESH_PATHS`, `subscribeToSession`, `sessionListeners` y
    `forceLogout`.
- `topics.ts`: `WS_ACCESS_TOKEN_PARAM` y `WS_CLOSE_CODES.TOKEN_EXPIRED`.

### 6.2 `src/services/api/httpClient.ts`

- `API_BASE_URL = import.meta.env.VITE_API_BASE_URL` (`/api/v1`).
- Cada request:
  - `fetch(url, { credentials: "same-origin", headers: { "X-Client-Ajax": "1", ... } })`;
  - sin `Authorization`.
- Respuesta **418** → llamar a `notifySessionExpired()` y rechazar con
  `ApiError(418, …)`.
- Módulo nuevo `src/services/api/session.ts` con
  `setOnSessionExpired(handler)` y `notifySessionExpired()`. Lo usan
  `httpClient` y `wsClient`; el handler lo registra `AuthProvider`. Llamadas
  repetidas mientras ya se está redirigiendo no deben disparar el handler
  dos veces.
- `getBlob` sigue igual, sin token.

### 6.3 WebSocket: `src/services/websocket/wsClient.ts` y `topics.ts`

- URL: `${wsBaseUrl()}${WS_TOPIC_PATHS[topic]}`, sin query de token.
  `wsBaseUrl()` se deriva de `window.location` (4.2).
- Quitar el chequeo "sin sesión no intento conectarme": quien decide es
  `ProtectedRoute`. Si no hay sesión, el servidor cierra con 1008.
- Cierre `1008` → `notifySessionExpired()` y no reconectar.
- Quitar la rama `4401` y `renewAndReconnect`.
- `1013` y `4409` sin cambios.

### 6.4 `src/features/realtime/hooks/useReactorState.ts`

Quitar `getAccessToken` y `subscribeToSession`. El cliente se abre mientras el
componente esté montado: con la sesión cerrada, `ProtectedRoute` desmonta la
pantalla y el hook cierra la conexión en su cleanup.

### 6.5 Sesión: `src/app/providers/authContext.ts` y `AuthProvider.tsx`

```ts
export type AuthStatus = "loading" | "authenticated" | "anonymous";
export interface AuthUser { id: string; names: string | null; lastNames: string | null; fullName: string; }
export interface AuthContextValue {
  status: AuthStatus;
  user: AuthUser | null;
  login: (returnTo?: string) => void;   // navegación al backend
  logout: () => void;                   // navegación al backend
}
```

- Al montar: `authApi.me()`.
  - 200 → `authenticated`;
  - 418 → `anonymous`;
  - otro error → `anonymous`, con un error visible (la pantalla de login
    muestra "No se pudo verificar la sesión").
- `login(returnTo = "/")`:
  `window.location.assign(authApi.loginUrl(returnTo))`.
- `logout()`: `window.location.assign(authApi.logoutUrl())`.
- `setOnSessionExpired(() => window.location.assign("/login?error=session_expired&to=" + encodeURIComponent(path actual)))`,
  equivalente al diálogo "Se cerró la sesión" de `front-admin`.
- Mapear la respuesta snake_case del backend a camelCase.

### 6.6 `src/features/auth/`

- `services/authApi.ts`:
  - `me()` → `httpClient.get<MeResponse>(ENDPOINTS.auth.me)`;
  - `loginUrl(to)` → `${API_BASE_URL}/auth/login?to=${encodeURIComponent(to)}`;
  - `logoutUrl()` → `${API_BASE_URL}/auth/logout`.
- `src/services/api/endpoints.ts`: `auth: { login: "/auth/login", logout: "/auth/logout", me: "/auth/me" }`.
  Quitar `refresh`.
- `types.ts`: reemplazar por `AuthUser` (6.5).
- `hooks/useAuth.ts`: sin cambios.
- `pages/LoginPage.tsx`:
  - portar el layout de `docs/design/frontend-prototype/src/Login.jsx`:
    - fondo verde con patrón de plano;
    - wordmark SSE;
    - tarjeta blanca centrada;
    - escudos institucionales.
  - En lugar de usuario y contraseña, **un botón "Ingresar con cuenta UNC"**
    que llama a `login(to)`; `to` sale de `?to=` y se valida que sea una ruta
    interna.
  - Mensajes según `?error=`:
    - `cas_rejected`: "No se pudo completar el ingreso, intentá de nuevo";
    - `cas_unavailable`: "El Autenticador de la UNC no está disponible";
    - `session_expired`: "Se cerró la sesión. Ingresá nuevamente".
  - Si `status === "authenticated"` → `<Navigate to={returnTo} replace />`
    (el `?to=` saneado; sin `to`, `/`).
  - Mantener visible el selector de idioma del prototipo.
- **No** crear página de callback: el callback lo atiende el backend.

### 6.7 Rutas y layout

- `src/app/ProtectedRoute.tsx` (nuevo):
  - `loading` → indicador de carga, sin redirigir;
  - `anonymous` →
    `<Navigate to={"/login?to=" + encodeURIComponent(location.pathname + location.search)} replace />`;
  - `authenticated` → `<Outlet />`.
- `src/app/routes.tsx`: envolver la ruta del `AppShell` con
  `<Route element={<ProtectedRoute />}>`. `/login` queda pública.
- `src/app/AppShell.tsx`:
  - `{t("nav.welcome")}, {user.fullName}`;
  - el botón de logout llama a `logout()`, que navega al backend; quitar
    `navigate("/login")`.
- `src/App.tsx`: sin cambios estructurales. `AuthProvider` puede quedar
  fuera de `BrowserRouter` porque navega con `window.location`.

### 6.8 i18n

Agregar en `src/i18n/locales/{es,en,pt}/auth.json` las claves:

- botón, ayuda breve, "Verificando sesión…";
- los tres mensajes de error de 6.6.

El test de setup hace fallar las claves inexistentes.

### 6.9 Tests del frontend

- `httpClient.test.ts`, reescribir:
  - manda `X-Client-Ajax` y `credentials`;
  - un 418 llama a `notifySessionExpired` y rechaza;
  - otros errores no tocan la sesión;
  - query string;
  - `getBlob`.
  
  Borrar los de refresh y single-flight.
- `wsClient.test.ts`:
  - URL sin token y derivada de `location`;
  - 1008 notifica la expiración y no reconecta;
  - borrar los de 4401;
  - mantener backoff, 1013 y 4409.
- `useReactorState.test.ts` y `useRealtimeSocket.test.ts`: quitar
  `setSessionTokens`.
- `LoginPage.test.tsx`:
  - el botón navega a `loginUrl(to)`;
  - muestra cada error;
  - redirige si ya hay sesión.
- `AuthProvider.test.tsx` (nuevo):
  - `me` 200 → `authenticated`;
  - 418 → `anonymous`;
  - `logout` navega a la URL del backend.
- `ProtectedRoute.test.tsx` (nuevo):
  - `loading` no redirige;
  - `anonymous` redirige con `to`;
  - `authenticated` renderiza.

---

## 7. Infraestructura y scripts

### 7.1 `infra/cas-mock/` (nuevo, solo desarrollo)

App FastAPI mínima con su `Dockerfile`, que imita al CAS de la UNC.

- `GET /login?service=…`:
  - si hay cookie de sesión del mock → redirige al `service` con un ticket;
  - si no → formulario para elegir uno de **3 usuarios precargados** o
    escribir `_id`, `names` y `lastNames`.
  - Redirige a `service?ticket=ST-<aleatorio>`.
- `GET /p3/proxyValidate` y `/p3/serviceValidate`, con `service` y `ticket`:
  - XML CAS 3.0 idéntico al real;
  - cada ticket sirve **una vez** y vence a los 10 s;
  - si el `service` no coincide con el de `/login` → `INVALID_SERVICE`;
  - atributos como elementos `cas:_id`, `cas:names` y `cas:lastNames`.
- `GET /logout?service=…`:
  - borra la cookie del mock;
  - si se configuró `SLO_ENABLED`, hace `POST` del `logoutRequest` SAML al
    service de cada ticket emitido a ese usuario (para probar el SLO);
  - redirige a `service`.
- Agregarlo a `docker-compose.yml` como `cas-mock`. **Nunca debe formar parte
  de un despliegue.** Documentarlo en el README.

### 7.2 Scripts

- `scripts/dev/access_token.py` → reemplazar por `scripts/dev/dev_session.py`:
  - crea una fila en `user_sessions` (`--user`, `--hours`);
  - imprime el valor de cookie para `curl -b "sse_session=…"` y para el
    script de performance.
- `scripts/perf/realtime_latency.py`: en lugar de `?access_token=`, mandar
  los headers `Cookie: sse_session=…` y `Origin: <allowed_origin>`. Obtener
  la sesión con la misma función que `dev_session.py`.

### 7.3 Producción (`infra/nginx/`, tarea 1.14)

- Mismo dominio:
  - `/` sirve el build del SPA, con fallback a `index.html`;
  - `/api/` hace proxy al backend, con `Upgrade`/`Connection` para WS.
- uvicorn con `--proxy-headers --forwarded-allow-ips=<ip de nginx>` para la
  IP real en la auditoría.
- `/api/v1/auth/validate` tiene que ser **alcanzable desde
  `autenticar.unc.edu.ar`** para el SLO.
- Enmascarar `ticket=` en el `log_format` de nginx.
- `SESSION_COOKIE_SECURE=true` y
  `CAS_SERVICE_URL=https://<dominio>`.

---

## 8. Documentación

- **ADR nuevo `docs/decisions/0003-autenticacion-con-cas.md`.** Contenido:
  - contexto: patrón de la UNC (sección 1 de este documento);
  - decisión: secciones 3 y 4;
  - alternativas descartadas y por qué:
    - JWT + refresh token en el navegador: no permite SLO limpio, expone
      tokens a JS y se aparta del patrón UNC;
    - callback en el frontend: el ticket pasaría por JS;
    - roles y lista de usuarios: decisión del equipo.
  - RF03 (bloqueo por intentos fallidos) queda a cargo de CAS.
  - Sección "Registro" vacía, para el número de ticket de PSI y el
    `serviceId` aprobado.
- `docs/decisions/0005-autenticacion-websocket.md`: estado "Reemplazado por
  ADR 0003". Agregar una nota al inicio que explique que el WS ahora se
  autentica con la cookie de sesión y el chequeo de `Origin`.
- `docs/architecture/websocket-protocol.md`: reescribir la sección de
  autenticación (cookie + `Origin`) y la tabla de códigos de cierre (sin
  `4401`; `1008` = volver al login).
- `docs/architecture/overview.md`:
  - "Auth JWT propio (access + refresh)" → "Sesión de servidor iniciada con
    CAS de la UNC";
  - reemplazar el bloque "Login: existen DOS integraciones externas";
  - mencionar el mock de CAS.
- `docs/architecture/data-model.md`: sacar `refresh_tokens` y
  `login_attempts` y documentar `user_sessions`.
- `docs/api/README.md`: endpoints `/auth/*` nuevos, la convención 418 y el
  header `X-Client-Ajax`.
- `README.md`:
  - "Stack confirmado";
  - Quickstart: el SSE se usa por `http://localhost:5173` y el login pasa
    por el mock en `http://localhost:8081`;
  - verificación con `curl`.
- `apps/backend/README.md` y `apps/frontend/README.md`: variables nuevas.

---

## 9. Orden de implementación y verificación

1. **Fase A, backend base.** Settings, excepciones, borrado de JWT y
   adapters, modelo y migración, validador y tests del validador.
   - Verificar: `alembic upgrade head`, `alembic downgrade -1`,
     `alembic upgrade head`, `pytest tests/domains/auth`.
2. **Fase B, sesión y endpoints.** Repositorio, servicio, dependencies,
   router, CSRF, auditoría, `user.id` en los routers y tests de routers de
   dominio.
   - Verificar: `pytest` completo y `ruff check .`.
3. **Fase C, WebSocket.** Dependencies WS, registro por sesión, vigilante y
   tests.
4. **Fase D, mock de CAS.** `infra/cas-mock` y compose.
   - Verificar:
     - `docker compose up --build`;
     - en el navegador, `http://localhost:8000/api/v1/auth/login` → mock →
       vuelve con cookie;
     - `curl -b "sse_session=…" http://localhost:8000/api/v1/auth/me`.
5. **Fase E, frontend.** Proxy de Vite, httpClient, session.ts, wsClient,
   AuthProvider, ProtectedRoute, LoginPage, AppShell, i18n y tests.
   - Verificar: `npm test`, `npm run lint`, `npx tsc -b`.
6. **Fase F, scripts y docs.** `dev_session.py`, el script de perf, ADR 0003
   y el resto de la sección 8.
7. **Prueba manual de punta a punta contra el mock:**
   - entrar a `/realtime` sin sesión → `/login?to=/realtime` → botón → mock →
     vuelve a `/realtime`;
   - F5 mantiene la sesión;
   - el WebSocket de estado del reactor conecta;
   - logout → mock → `/login`; el siguiente login vuelve a pedir el usuario;
   - SLO desde el mock cierra la sesión y corta el WS (1008 → login);
   - un ticket reutilizado da `cas_rejected`;
   - con el mock detenido, da `cas_unavailable`;
   - `audit_logs` tiene `login`, `logout` y `slo` con IP;
   - búsqueda de restos: `grep -rnE "access_token|refresh_token|jwt|CredentialsProvider|external_auth|LoginAttempt|devSession|VITE_DEV_ACCESS_TOKEN|4401"`
     no debe devolver código vivo. Solo puede aparecer en ADRs históricos o
     en este documento.

---

## 10. Pendientes que no resuelve el código (para el equipo)

- **Alta en PSI** (tarea 1.15, `https://ticket.psi.unc.edu.ar/`). Datos:
  - service `https://<dominio>/api/v1/auth/validate`;
  - nombre "SSE – Reactor RA-0";
  - contacto y descripción;
  - `hybridLogin: no`;
  - atributos por defecto.
- **Preguntas para PSI:**
  1. ¿Entrega `names` y `lastNames` por defecto? Los templates no los leen
     de CAS: los buscan en Yuli.
  2. ¿Está habilitado el Single Logout hacia el servicio?
  3. ¿`/logout` respeta `service`?
  4. ¿Se puede registrar `http://localhost:5173` en
     `https://sso.dev.unc.edu.ar` para desarrollo?
  5. ¿Cuánto dura la sesión de CAS?
- **Issues de GitHub:** las tareas 1.3 a 1.14, la 1.16 y las 4.1 a 4.3 ya
  se reescribieron según este documento.
- **Milestone 4 (inactividad):** en la Milestone 1, `resolve()` actualiza
  `last_seen_at` en cada request y el default de `SESSION_IDLE_MINUTES` es
  60. La tarea 4.2 cambia ese comportamiento:
  - solo `POST /auth/activity` actualiza `last_seen_at`;
  - el default pasa a 5 minutos;
  - la inactividad se informa con 418 `session_idle` en REST y `1008`
    `session_idle` en WebSocket.
  
  No adelantar ese cambio a la Milestone 1.
