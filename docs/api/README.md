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
| `GET /auth/validate?ticket=ST-…` | No | La URL de servicio que registra CAS; la visita el navegador al volver de CAS. Valida el ticket, crea la sesion, setea `sse_session` y responde 302 a `to`. Ticket rechazado: 302 `/login?error=cas_rejected`. CAS caido: 302 `/login?error=cas_unavailable`. |
| `POST /auth/validate` | No | Single Logout: lo llama CAS con un `logoutRequest` SAML. Borra la sesion creada con ese ticket y cierra sus WebSocket. 200 si borro una sesion; 202 si no habia, si el aviso no se entiende o si `CAS_SLO_ENABLED=false`. |
| `GET /auth/me` | Si | `200 { id, names, last_names, full_name }`. 418 sin sesion. |
| `GET /auth/logout` | No | Navegacion. Borra la sesion y la cookie, cierra sus WebSocket y responde 302 a `{CAS_URL}/logout?service=<{CAS_SERVICE_URL}/login>`, que cierra tambien la sesion de CAS. Es idempotente. |

`login` y `logout` son navegaciones (`window.location`), no `fetch`: tienen
que terminar en una redireccion a CAS.

Cada validacion de ticket (exitosa o no), cada logout y cada Single Logout
que cierra una sesion quedan en `audit_logs` (ver
`docs/architecture/data-model.md`). Un `GET /auth/validate` sin ticket no se
registra: no hubo intento de login.

### Sin sesion: 418

Todo endpoint protegido responde **418** si no hay sesion, si vencio o si
fue revocada. Es la convencion de `connect-cas2` y `cas-client` que usan los
templates de la UNC. El SPA lo trata como "Se cerro la sesion" y vuelve al
login. Los WebSocket, en el mismo caso, cierran con `1008`.

### Header `X-Client-Ajax`

El SPA manda `X-Client-Ajax: 1` en todo request. Es obligatorio en los que
modifican estado (POST, PUT, PATCH y DELETE): sin el, **403**. Es la
proteccion contra CSRF junto con `SameSite=Lax`: sin CORS, un sitio ajeno no
puede mandar ese header.

Unica excepcion: `POST /auth/validate`, que lo llama CAS para el Single
Logout.
