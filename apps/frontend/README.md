# Frontend — SSE RA-0 (React + TypeScript + Vite)

## Desarrollo local

```
npm install
cp .env.example .env
npm run dev
```

Con `npm run dev` fuera de Docker, el resto se levanta sin el frontend de
Compose, que ocuparia el puerto 5173: `docker compose up -d backend` (arrastra
la base, el broker y el mock de CAS). El proxy de Vite manda `/api` a
`http://localhost:8000`.

### Variables (`.env`)

| Variable | Valor en desarrollo | Para que |
|---|---|---|
| `VITE_API_BASE_URL` | `/api/v1` | Base de REST, relativa: mismo origen que el SPA. La del WebSocket se deriva de la pagina (`src/services/websocket/wsClient.ts`). |
| `API_PROXY_TARGET` | `http://backend:8000` | A donde manda `/api` el proxy de Vite (`vite.config.ts`). Sin prefijo `VITE_`: no llega al bundle. Solo la toma Docker Compose; con `npm run dev` fuera de Docker se usa `http://localhost:8000` (para otro destino, exportarla en la shell). |

### Sesion

El SSE se usa siempre por `http://localhost:5173`: el proxy de Vite manda
`/api` (REST y WebSocket) al backend (`API_PROXY_TARGET`), asi que el SPA y la
API comparten origen y la cookie de sesion viaja sola. El login pasa por el
Autenticador de la UNC (CAS); en local, por el mock de `docker compose`
(`http://localhost:8081`), que entra sin contrasena. El frontend no guarda
tokens: la sesion es una cookie httpOnly del backend (ADR 0003).

- `src/app/providers/AuthProvider.tsx` pregunta a `GET /auth/me` al cargar
  y da `status` (`loading`, `authenticated` o `anonymous`), el usuario,
  `login()` y `logout()`.
- `src/app/ProtectedRoute.tsx` guarda todas las rutas salvo `/login`: mientras
  se verifica la sesion muestra una espera; sin sesion, lleva a
  `/login?to=<ruta pedida>`. Despues de ingresar, el backend redirige a `to`.
- `login()` y `logout()` son navegaciones al backend (`/api/v1/auth/login` y
  `/api/v1/auth/logout`), no `fetch`: tienen que pasar por CAS. El logout
  cierra la sesion del SSE y la de CAS, y vuelve a `/login`.
- Un 418 de REST (`src/services/api/httpClient.ts`) o un cierre 1008 del
  WebSocket (`src/services/websocket/wsClient.ts`) dicen que la sesion se
  cerro (logout en otra pestana, Single Logout, vencimiento): la pagina va a
  `/login?error=session_expired&to=<ruta actual>`. Salvo que haya vencido por
  inactividad (ver abajo).

### Cierre por inactividad

La sesion se cierra tras `SESSION_IDLE_MINUTES` sin actividad (5 por
defecto), con un aviso 60 s antes. La politica esta en el ADR 0007
(`docs/decisions/0007-inactividad-de-sesion.md`). El que garantiza el limite
es el backend; el navegador lo hace visible, avisa antes y le cuenta la
actividad.

- **El detector** es `src/features/auth/hooks/useIdleTimer.ts`. Lo usa
  `AuthProvider`, solo con sesion, con el tiempo que da `GET /auth/me`
  (`idle_timeout_seconds`). Cuenta con la hora real (`Date.now()`) y vuelve
  a mirarla en `visibilitychange`: el navegador frena los timers de las
  pestanas ocultas, y una pestana que vuelve despues del limite cierra en el
  acto.
- **El aviso** es `src/features/auth/components/IdleWarningDialog.tsx`,
  montado en `AppShell`. Aparece 60 s antes del cierre (`WARN_BEFORE_MS`,
  relativo al cierre) con la cuenta regresiva y dos botones: "Seguir
  conectado" (`idle.stayConnected()`) y "Cerrar sesion ahora" (el logout
  manual). Es un `alertdialog` modal con el foco en "Seguir conectado". Solo
  muestra el estado del contexto (`idle.warning`, `idle.closesAt`): que
  aparezca y se cierre en todas las pestanas lo resuelve la cuenta.
- **Que cuenta como actividad**: `pointerdown`, `pointermove`, `keydown`,
  `wheel`, `scroll` y `touchstart`, y mirar Tiempo Real en vivo (D1). Esto
  ultimo lo avisa la pantalla con `markActivity()`
  (`src/features/auth/services/activity.ts`) con cada muestra que llega, si
  la pestana esta visible y la operacion en curso. Con el aviso activo solo
  cuenta "Seguir conectado" (`idle.stayConnected()` del contexto de sesion).
- **Avisos al servidor**: solo `POST /auth/activity` extiende la sesion; las
  demas requests no. Se manda como mucho una vez por minuto, con los dos
  bordes de la ventana: la primera actividad tras un minuto sin envios va en
  el momento, y si hubo actividad durante la ventana, se manda otra vez al
  cumplirse. "Seguir conectado" manda en el momento. Si se cierra o recarga
  la pestana con actividad sin avisar, se avisa en ese momento (`pagehide`,
  con `fetch` `keepalive`).
- **Varias pestanas**: se sincronizan por `BroadcastChannel("sse-session")`
  con tres mensajes: `activity` (reinicia la cuenta en todas y comparte la
  ventana de envios), `warning` (el aviso aparece en todas a la vez) y
  `closed` (la pestana que cierra lo avisa y las demas van directo a
  `/login?reason=idle`).
- **El cierre** es `logout("idle")`: el mismo logout de siempre, con
  `?reason=idle`. Cierra tambien la sesion de CAS, que vuelve a
  `/login?reason=idle`, y la pantalla de login muestra "Su sesion se cerro
  por inactividad".

En que se distingue del vencimiento comun: si el backend ya dio la sesion por
inactiva (p. ej. al volver de una suspension de la PC), responde 418 con
`code = "session_idle"` o cierra el WebSocket con 1008 y motivo
`session_idle`. `notifySessionExpired()` (`src/services/api/session.ts`) lo
distingue y se hace el mismo `logout("idle")`: la sesion del SSE ya no
existe, pero la de CAS si, y hay que cerrarla. Cualquier otro 418 o 1008 es
el vencimiento comun, que vuelve al login sin pasar por CAS. Dos casos se
tratan igual que la inactividad:

- **Al cargar la pagina**, `GET /auth/me` responde 418 `session_idle` (p. ej.
  al volver a abrir el navegador pasado el limite). No se muestra el login:
  "Ingresar" entraria sin contrasena, porque CAS sigue abierto.
- **Un vencimiento comun con la cuenta local ya cumplida.** Solo el primero
  que detecta la sesion inactiva recibe `session_idle`: el backend la borra,
  y lo que llega despues es `session_required`. Al volver de una suspension,
  el `session_idle` se lo pudo haber llevado el WebSocket mientras la PC
  dormia.

Para probar el aviso sin esperar 5 minutos, `SESSION_IDLE_MINUTES=2` en
`apps/backend/.env` (es el minimo).

## Tests

```
npm run test
```

Corren en Node, sin DOM: las pantallas se renderizan a HTML con
`react-dom/server` y la logica se prueba aparte, sin React. Un test que
necesita clics, foco o eventos de la pagina pide DOM solo para su archivo,
con `// @vitest-environment happy-dom` en la primera linea (p. ej.
`IdleWarningDialog.test.tsx`).

Pantallas portadas desde el prototipo de Claude Design (`SSE V1.zip`):
Home, Login, Realtime, Historicals (ex-"Histories"), Help, About. La de
Suggestions no se porto: el modulo de sugerencias quedo fuera de alcance. Ver `src/features/*` y
`src/components/charts/README.md` para la abstraccion de graficos.

El texto de la pantalla de Ayuda vive en Markdown en `src/content/help/` (un
archivo por seccion y por idioma). Convencion en
`docs/manual-usuario/README.md`.

Los textos de la interfaz estan en `src/i18n/locales/<idioma>/<namespace>.json`
(es, en y pt). Una clave nueva va en los tres idiomas: `src/i18n/locales.test.ts`
falla si falta en alguno. Fechas y numeros se formatean con `src/i18n/format.ts`,
nunca con un locale fijo. Ver ADR 0008.
