# Documentacion de API

FastAPI expone OpenAPI automaticamente en `/docs` y `/openapi.json`.
Esta carpeta queda reservada para exportar ese contrato (ej. para
generar un cliente TypeScript o una coleccion de Postman) cuando los
endpoints dejen de ser stubs.

Este documento registra las convenciones que el esquema OpenAPI no
expresa bien.

## Autenticacion

Contrato acordado en `docs/decisions/0003-autenticacion-con-cas.md`. Los
WebSocket usan la misma sesion, con la cookie y el header `Origin` (ver
`docs/architecture/websocket-protocol.md`).

La sesion es de servidor y se identifica con la cookie `sse_session`
(`HttpOnly`, `SameSite=Lax`). El SPA y la API comparten origen, asi que el
navegador la manda solo: no hay header `Authorization` ni CORS.

### Endpoints `/api/v1/auth/*`

| Metodo y ruta | Sesion | Comportamiento |
|---|---|---|
| `GET /auth/login?to=<ruta>` | No | Navegacion. Si ya hay sesion, 302 a `to`. Si no, guarda `to` y responde 302 a `{CAS_URL}/login?service=…`. `to` tiene que ser una ruta interna (empieza con `/`, no con `//` ni con `/api/`); si no, se usa `/`. |
| `GET /auth/validate?ticket=ST-…` | No | La URL de servicio que registra CAS; la visita el navegador al volver de CAS. Valida el ticket, crea la sesion, setea `sse_session` y responde 302 a `to`. Ticket rechazado: 302 `/login?error=cas_rejected`. CAS caido: 302 `/login?error=cas_unavailable`. Solo acepta el ticket si el login empezo en ese navegador con `GET /auth/login` (la cookie `sse_return_to`); si no, 302 `/login?error=cas_rejected` sin consultar a CAS ni auditar (defensa contra CSRF de login). |
| `POST /auth/validate` | No | Single Logout: lo llama CAS con un `logoutRequest` SAML. Borra la sesion creada con ese ticket y cierra sus WebSocket. 200 si borro una sesion; 202 si no habia, si el aviso no se entiende o si `CAS_SLO_ENABLED=false`; 413 si el cuerpo pasa de 64 KiB. |
| `GET /auth/me` | Si | `200 { id, names, last_names, full_name, idle_timeout_seconds }`. `idle_timeout_seconds` es `SESSION_IDLE_MINUTES` en segundos: con ese valor cuenta el SPA la inactividad. 418 sin sesion. |
| `POST /auth/activity` | Si | Actividad del usuario: es lo **unico** que extiende la sesion (ver "Inactividad"). Exige `X-Client-Ajax`. `204` sin cuerpo; un aviso a menos de 30 s del ultimo que se guardo se descarta y responde `204` igual. |
| `GET /auth/logout?reason=idle` | No | Navegacion. Borra la sesion y la cookie, cierra sus WebSocket y responde 302 a `{CAS_URL}/logout?service=<{CAS_SERVICE_URL}/login>`, que cierra tambien la sesion de CAS. Con `reason=idle` (cierre por inactividad), la vuelta es `service=<{CAS_SERVICE_URL}/login?reason=idle>`; `reason` es opcional y cualquier otro valor se ignora. Es idempotente. Una navegacion que empezo en otro sitio (`Sec-Fetch-Site: cross-site` o `same-site`, p. ej. un link desde otro sistema de la UNC) no cierra nada y responde 302 a `/` (defensa contra CSRF de logout). |

`login` y `logout` son navegaciones (`window.location`), no `fetch`: tienen
que terminar en una redireccion a CAS.

Cada validacion de ticket (exitosa o no), cada logout y cada Single Logout
que cierra una sesion quedan en `audit_logs` (ver
`docs/architecture/data-model.md`). Un `GET /auth/validate` sin ticket no se
registra: no hubo intento de login. El cierre por inactividad es un `logout`
con `detail = idle`.

`GET /auth/login` con una sesion que vencio por inactividad no pasa por CAS:
responde 302 a `/api/v1/auth/logout?reason=idle`, porque la sesion de CAS
sigue abierta y el login entraria sin pedir la contrasena.

### Inactividad

Ver `docs/decisions/0007-inactividad-de-sesion.md`. La sesion vence a los
`SESSION_IDLE_MINUTES` (5 por defecto) sin actividad del usuario, y a las
`SESSION_MAX_HOURS` (12) en cualquier caso.

- Solo `POST /auth/activity` actualiza la ultima actividad. Las demas
  requests y los WebSocket **no** extienden la sesion: el SPA los hace solo,
  aunque no haya nadie delante.
- Un cliente que no es el SPA (un script con la sesion de
  `scripts/dev/dev_session.py`) tiene que llamarlo para no perder la sesion
  a los 5 minutos.

### Sin sesion: 418

Todo endpoint protegido responde **418** si no hay sesion, si vencio o si
fue revocada. Es la convencion de `connect-cas2` y `cas-client` que usan los
templates de la UNC. Los WebSocket, en el mismo caso, cierran con `1008`.

El cuerpo trae `detail` (texto para humanos) y `code`, que es por lo que
decide el SPA:

| `code` | Cuando | Que hace el SPA |
|---|---|---|
| `session_idle` | La sesion vencio por inactividad | El cierre por inactividad: navega a `GET /auth/logout?reason=idle` |
| `session_required` | Cualquier otro caso: sin cookie, sesion inexistente o cerrada, vida maxima cumplida | "Se cerro la sesion": vuelve al login |

```json
{ "detail": "Sesión cerrada por inactividad", "code": "session_idle" }
```

### Header `X-Client-Ajax`

El SPA manda `X-Client-Ajax: 1` en todo request. Es obligatorio en los que
modifican estado (POST, PUT, PATCH y DELETE): sin el, **403**. Es la
proteccion contra CSRF junto con `SameSite=Lax`: sin CORS, un sitio ajeno no
puede mandar ese header.

Unica excepcion: `POST /auth/validate`, que lo llama CAS para el Single
Logout.
