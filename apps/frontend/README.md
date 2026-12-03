# Frontend — SSE RA-0 (React + TypeScript + Vite)

## Desarrollo local

```
npm install
cp .env.example .env
npm run dev
```

### Sesion

El SSE se usa siempre por `http://localhost:5173`: el proxy de Vite manda
`/api` (REST y WebSocket) al backend (`API_PROXY_TARGET`), asi que el SPA y la
API comparten origen y la cookie de sesion viaja sola. El login pasa por el
Autenticador de la UNC (CAS); en local, por el mock de `docker compose`
(`http://localhost:8081`), que entra sin contrasena. El frontend no guarda
tokens: ver `src/app/providers/AuthProvider.tsx` y ADR 0003.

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
