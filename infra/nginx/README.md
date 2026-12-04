# Nginx y despliegue de prueba

Reverse proxy del SSE con TLS (tarea 1.14). Da la URL HTTPS que CAS exige
para registrar el servicio y sirve SPA y API bajo el mismo origen, como pide
`docs/decisions/0003-autenticacion-con-cas.md`:

- `/` sirve el build del SPA, con fallback a `index.html` para las rutas de
  React;
- `/api/` va al backend, incluidos los WebSocket (`Upgrade`/`Connection`) y
  el `POST` de Single Logout que manda CAS a `/api/v1/auth/validate`;
- `http://` redirige a `https://`, salvo el desafio de Let's Encrypt.

Asi la cookie de sesion es de primera parte y no hace falta CORS.

| Archivo | Que es |
|---|---|
| `templates/default.conf.template` | Configuracion de nginx. La imagen la pasa por `envsubst` al arrancar (solo las variables `SSE_*`). |
| `certs/` | Certificado y clave por defecto (`fullchain.pem`, `privkey.pem`). No se versionan. |
| `../../docker-compose.deploy.yml` | El stack del despliegue de prueba. |
| `../../.env.deploy.example` | Sus variables. |
| `../../scripts/deploy/check_deploy.sh` | Verifica los criterios de aceptacion. |

## El stack

`docker-compose.deploy.yml` es el stack de desarrollo detras de nginx, con
estas diferencias:

- **Sin el mock de CAS.** El backend usa el Autenticador real:
  - `CAS_URL=https://autenticar.unc.edu.ar`, sin `CAS_INTERNAL_URL`;
  - `CAS_SERVICE_URL=https://<SSE_DOMAIN>`, asi que la service URL es
    `https://<SSE_DOMAIN>/api/v1/auth/validate`;
  - `SESSION_COOKIE_SECURE=true`.
- **Solo nginx publica puertos** (80 y 443). Postgres, MQTT y el backend
  quedan dentro de la red de Compose.
- **El backend corre sin `--reload`**, aplica las migraciones al arrancar y
  usa `--proxy-headers --forwarded-allow-ips=<NGINX_IP>`. nginx tiene IP
  fija en la red de Compose y pisa el `X-Forwarded-For` con la IP del
  cliente, asi la auditoria registra la IP real, y un cliente que mande su
  propio `X-Forwarded-For` no puede cambiarla.
- **El SPA se compila** (`frontend-build`, que termina) en un volumen que
  nginx sirve. No hay dev server de Vite.
- Proyecto `sse-ra0-deploy`: volumenes propios, no comparte datos con el
  stack de desarrollo.
- **Headers de seguridad.** Ademas de HSTS y `nosniff`: una
  `Content-Security-Policy` que solo permite el propio origen (el SPA, sus
  tipografias y la API; el WebSocket por `wss://<SSE_DOMAIN>`),
  `frame-ancestors 'none'` y `X-Frame-Options: DENY` contra el clickjacking,
  `Referrer-Policy: same-origin` y una `Permissions-Policy` que apaga
  camara, microfono, ubicacion y pagos. Si una pantalla nueva carga algo de
  otro origen, hay que sumarlo a la CSP en la plantilla.
- **Rate limiting del login.** `GET /api/v1/auth/login` y `/validate`: 60
  pedidos por minuto por IP, con rafagas de 60 (una clase entera que entra
  a la vez desde la misma IP). Pasado eso, 429. El `POST /validate` (Single
  Logout, que manda el servidor de CAS) no se limita.

Las imagenes de backend y frontend son las de desarrollo. Las de produccion
(multi-stage) quedan para otra milestone.

## Levantarlo

Requisitos en el servidor:

- Docker y Compose v2;
- los puertos 80 y 443 libres;
- el dominio apuntando al servidor;
- un certificado para el dominio (ver "Certificado").

```
cp .env.deploy.example .env.deploy     # SSE_DOMAIN y POSTGRES_PASSWORD
docker compose -f docker-compose.deploy.yml --env-file .env.deploy up -d --build
scripts/deploy/check_deploy.sh <dominio>
```

La clave de Postgres va tal cual a Postgres y dentro de `DATABASE_URL`: solo
letras, numeros, `-`, `.`, `_` y `~` (por ejemplo, `openssl rand -hex 24`).

Para actualizar, `git pull` y el mismo `up -d --build`: se recompila el SPA,
se reconstruye el backend y se aplican las migraciones nuevas. Los logs, con
`docker compose -f docker-compose.deploy.yml --env-file .env.deploy logs -f nginx backend`.

La FPGA simulada sirve para ver el tiempo real en la prueba:

```
docker compose -f docker-compose.deploy.yml --env-file .env.deploy exec backend python /scripts/mqtt/fpga.py start
```

## Certificado

nginx lee el certificado de `SSE_TLS_DIR`, montado en `/etc/nginx/tls`:

- `SSE_TLS_CERT` es la cadena completa;
- `SSE_TLS_KEY` es la clave privada.

Las dos rutas son relativas a ese directorio. nginx no arranca si no
existen.

**Certificado de la UNC o de otra CA.** Copiar los archivos a
`infra/nginx/certs/` como `fullchain.pem` (certificado y cadena
intermedia, en ese orden) y `privkey.pem`. No hace falta cambiar nada mas.

**Let's Encrypt.** El desafio HTTP-01 se responde desde el volumen
`sse_acme`, asi que nginx tiene que estar levantado antes del primer
certificado:

1. Levantar con un certificado autofirmado para que nginx arranque. Sirve
   el comando de "Probar en local" tal cual: nginx no exige que el
   certificado sea del dominio, y el navegador no le hace caso al HSTS de
   un certificado invalido.
2. Pedir el certificado. Escribe en `/etc/letsencrypt` del host:

   ```
   docker run --rm -v sse-ra0-deploy_sse_acme:/var/www/acme \
     -v /etc/letsencrypt:/etc/letsencrypt certbot/certbot \
     certonly --webroot -w /var/www/acme -d <dominio>
   ```
3. En `.env.deploy`, configurar:

   ```
   SSE_TLS_DIR=/etc/letsencrypt
   SSE_TLS_CERT=live/<dominio>/fullchain.pem
   SSE_TLS_KEY=live/<dominio>/privkey.pem
   ```

   Despues, `up -d nginx`. Se monta todo `/etc/letsencrypt` porque los
   archivos de `live/` son enlaces a `archive/`.
4. Para renovar, correr el mismo `docker run` con `renew` en lugar de
   `certonly ...` y despues:

   ```
   docker compose -f docker-compose.deploy.yml --env-file .env.deploy exec nginx nginx -s reload
   ```

   Conviene programarlo con un cron: los certificados vencen a los 90 dias.

## El ticket en los logs

El ticket de CAS viaja en la URL de `/api/v1/auth/validate?ticket=ST-...`, y
quien lo lea del log antes de que se use puede abrir una sesion. Se
enmascara en dos lugares:

- en el log de acceso de nginx (formato `sse_redacted`: el request y el
  Referer, como `ticket=[REDACTED]`);
- en el de uvicorn (`app/config/logging.py`).

El log de errores de nginx no se puede enmascarar. Ahi aparece el request
cuando el backend no responde, por ejemplo
`upstream timed out ... request: "GET /api/v1/auth/validate?ticket=..."`. Un
ticket vence a los pocos segundos y sirve una sola vez, pero ese log tiene
que tener el mismo acceso restringido que el resto del servidor.

## Requisitos de red

- **Salida a `https://autenticar.unc.edu.ar`**: el backend valida ahi cada
  ticket. `check_deploy.sh` lo prueba desde el contenedor.
- **Entrada desde `autenticar.unc.edu.ar`**: CAS manda el Single Logout con
  un `POST` a `https://<dominio>/api/v1/auth/validate`. No se puede probar
  desde el servidor del SSE: hay que confirmarlo con la red de la UNC, o
  verlo en el log de nginx (`POST /api/v1/auth/validate`) despues de cerrar
  la sesion en otro sistema de la UNC.
- **IP real del cliente**: Docker la conserva para las conexiones IPv4 que
  llegan de afuera. Si el servidor recibe IPv6 y la red de Compose no lo
  tiene, el `docker-proxy` traduce la conexion y la auditoria registra la
  IP del gateway de la red de Compose. Lo mismo pasa al probar desde el
  propio servidor (`localhost`).

## Probar en local

Con `SSE_DOMAIN=localhost` y un certificado autofirmado:

```
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost" \
  -keyout infra/nginx/certs/privkey.pem -out infra/nginx/certs/fullchain.pem
cp .env.deploy.example .env.deploy     # SSE_DOMAIN=localhost, una clave y SSE_HSTS_MAX_AGE=0
docker compose -f docker-compose.deploy.yml --env-file .env.deploy up -d --build
CHECK_CACERT=infra/nginx/certs/fullchain.pem scripts/deploy/check_deploy.sh localhost
```

`SSE_HSTS_MAX_AGE=0` es necesario si se abre en el navegador: HSTS es por
host y no por puerto, y si no, el navegador pasaria a forzar `https` tambien
en el stack de desarrollo (`http://localhost:5173`).

El login no se completa: CAS solo acepta services registrados, y
`https://localhost/...` no lo esta. Para iniciar sesion en local esta el
stack de desarrollo con el mock (`docker compose up`, ver el README de la
raiz). Para bajar el de prueba y borrar sus datos:

```
docker compose -f docker-compose.deploy.yml --env-file .env.deploy down -v
```

## Pendientes para produccion

Quedaron abiertos al cerrar la tarea 1.14 (diciembre de 2026). El
despliegue se probo en `localhost` con un certificado autofirmado; nada de
esto se verifico todavia en el servidor real.

### Tramites y red (tarea 1.14)

- [ ] **Dominio del SSE.** Tramite pendiente. Al tenerlo, completar
  `SSE_DOMAIN` en `.env.deploy`.
- [ ] **Certificado TLS** para ese dominio, de la UNC o de Let's Encrypt (ver
  "Certificado").
- [ ] **Levantar el stack en el servidor** y correr
  `scripts/deploy/check_deploy.sh <dominio>` sin `CHECK_CACERT`: los cinco
  checks tienen que dar OK.
- [ ] **Entrada desde `autenticar.unc.edu.ar`** a
  `https://<dominio>/api/v1/auth/validate`, por donde llega el Single Logout.
  No se puede probar desde el servidor del SSE: confirmarlo con la red de la
  UNC, o buscar el `POST /api/v1/auth/validate` en el log de nginx despues de
  cerrar la sesion en otro sistema de la UNC.
- [ ] **IPv6.** Si el servidor recibe conexiones IPv6, la auditoria registra
  la IP del gateway de Docker en lugar de la del cliente (ver "Requisitos de
  red"). Si pasa, habilitar IPv6 en la red de Compose o desactivar el
  `docker-proxy` para IPv6.

### Para las tareas 1.15 y 1.16

- [ ] **Alta en PSI (1.15)** con la service URL
  `https://<dominio>/api/v1/auth/validate`. Anotar el ticket y el
  `serviceId` en la seccion "Registro" del ADR 0003.
- [ ] **Error 500 del Autenticador.** Con el service todavia sin registrar,
  `autenticar.unc.edu.ar/p3/proxyValidate` respondio HTTP 500 a un ticket
  invalido. El SSE lo trata como caida de CAS: redirige a
  `/login?error=cas_unavailable`, cuando corresponderia `cas_rejected`.
  Revisar en la 1.16, con el service ya registrado, que responde CAS ante un
  ticket invalido o reusado. Si sigue siendo 500, decidir si el validador
  (`app/domains/auth/cas/validator.py`) lo trata como rechazo.

### Limitaciones conocidas del despliegue de prueba

- **Imagenes de desarrollo.** Backend y frontend usan los Dockerfiles de
  desarrollo. Las imagenes de produccion (multi-stage) quedan para otra
  milestone.
- **Corte breve al actualizar.** Cada `up` recompila el SPA en el volumen
  que sirve nginx, y mientras tanto el sitio puede responder con errores
  unos segundos.
- **Renovacion del certificado.** Con Let's Encrypt, la renovacion y el
  `nginx -s reload` no estan automatizados: falta programarlos con un cron.
- **`scripts/` montado en el backend.** Incluye `dev_session.py`, que abre
  una sesion sin pasar por CAS. Solo se puede usar con `docker exec`, es
  decir, con acceso de root al servidor. Sacar el montaje en la imagen de
  produccion.
- **Log de errores de nginx.** Puede mostrar el ticket de CAS (ver "El
  ticket en los logs"). El acceso a ese log tiene que estar restringido.
- **Varios `ticket=` en una URL.** nginx enmascara solo el ultimo, que es el
  que valida el backend. CAS nunca arma URLs asi.
