#!/usr/bin/env bash
# Levanta el stack completo de desarrollo y lo deja listo para usar. Delega en
# el lanzador del SSE (scripts/launcher, `python3 -m sse_launcher up`):
#
#   1. Revisa los requisitos y, si Docker esta apagado, lo arranca.
#   2. Crea los .env que falten desde su .env.example y agrega a los
#      existentes las variables nuevas del ejemplo (con su valor de ejemplo).
#   3. Reconstruye las imagenes solo si cambiaron sus dependencias o sus
#      Dockerfiles (o el codigo del mock de CAS) y levanta los contenedores.
#   4. Renueva el node_modules del frontend si quedo viejo.
#   5. Espera a que backend y frontend respondan y aplica las migraciones.
#
# Uso:
#   scripts/dev/up.sh            # levanta y vuelve a la terminal
#   scripts/dev/up.sh -f         # ademas sigue los logs (Ctrl+C no baja el stack)
#   scripts/dev/up.sh --build    # fuerza la reconstruccion de las imagenes
#
# Necesita Python 3.10 o mas. Para bajarlo: python3 -m sse_launcher down
# desde scripts/launcher, o docker compose down (conservan los datos).
set -euo pipefail

cd "$(dirname "$0")/../.."

follow_logs=false
launcher_args=(up)
for arg in "$@"; do
  case "$arg" in
    -f | --logs) follow_logs=true ;;
    --build) launcher_args+=(--build) ;;
    -h | --help)
      sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "Opcion desconocida: $arg (ver $0 --help)" >&2
      exit 2
      ;;
  esac
done

step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die() {
  printf '\033[31m%s\033[0m\n' "$*" >&2
  exit 1
}

python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null ||
  die "Hace falta Python 3.10 o mas (python3)."

# El nucleo es el mismo que usa la ventana del lanzador.
(cd scripts/launcher && exec python3 -m sse_launcher "${launcher_args[@]}") || exit $?

# --- Resumen ------------------------------------------------------------------
# El mismo proyecto que el perfil de desarrollo del lanzador, aunque se cambie
# COMPOSE_PROJECT_NAME en el .env. Va tambien en la variable: en `ps` y `down`,
# Compose 2.34 le da prioridad al .env sobre -p (ver compose_command en
# scripts/launcher/sse_launcher/profiles.py).
compose() {
  COMPOSE_PROJECT_NAME=sse-ra0 docker compose -p sse-ra0 -f docker-compose.yml --env-file .env "$@"
}

# Puertos publicados (mismos defaults que docker-compose.yml).
set -a
# shellcheck disable=SC1091
. ./.env
set +a
frontend_url="http://localhost:${FRONTEND_PORT:-5173}"
backend_url="http://localhost:${BACKEND_PORT:-8000}"
cas_url="http://localhost:${CAS_MOCK_PORT:-8081}"

sermo=$(compose exec -T mqtt mosquitto_sub -t "${MQTT_TOPIC_SERMO:-ra0/sermo}" -C 1 -W 2 2>/dev/null || true)
idle=$(grep -m1 '^SESSION_IDLE_MINUTES=' apps/backend/.env | cut -d= -f2 || true)

step "Stack levantado"
compose ps --format 'table {{.Service}}\t{{.Status}}'
cat <<EOF

  SSE:          $frontend_url
  CAS simulado: $cas_url   (usuarios: mgonzalez, jnunez, lperez)
  API (docs):   $backend_url/docs

  Inactividad:  ${idle:-5} min (SESSION_IDLE_MINUTES en apps/backend/.env)
  SERMO:        ${sermo:-sin mensaje retenido}

  Operacion simulada:
    docker compose exec backend python /scripts/mqtt/fpga.py start
    docker compose exec backend python /scripts/mqtt/fpga.py stop
  Bajar el stack: docker compose down
EOF

if $follow_logs; then
  step "Logs (Ctrl+C para salir; el stack sigue arriba)"
  compose logs -f --tail=20
fi
