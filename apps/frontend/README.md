# Frontend — SSE RA-0 (React + TypeScript + Vite)

## Desarrollo local

```
npm install
cp .env.example .env
npm run dev
```

### Sesion de desarrollo (mientras no exista el login)

Todo lo protegido (REST y WebSocket) exige un access token, y el login
todavia no funciona (tareas 1.4, 1.5, 1.7 y 1.8). Para probar mientras tanto,
el backend emite un token de desarrollo:

```
docker compose exec backend python /scripts/dev/access_token.py
```

Copiarlo a `VITE_DEV_ACCESS_TOKEN` en `.env` y reiniciar `npm run dev`. Dura
8 h (`--minutes` para cambiarlo); al vencer, la sesion se cierra porque no hay
refresh token. Ver `src/services/api/devSession.ts`.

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
