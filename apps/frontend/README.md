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
  `/login?error=session_expired&to=<ruta actual>`.

## Tests

```
npm run test
```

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
