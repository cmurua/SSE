#!/usr/bin/env bash
# Levanta el stack completo de desarrollo y lo deja listo para usar:
#
#   1. Crea los .env que falten desde su .env.example y agrega a los
#      existentes las variables nuevas del ejemplo (con su valor de ejemplo).
#   2. Levanta los contenedores en segundo plano. Reconstruye las imagenes
#      solo si cambiaron sus dependencias o sus Dockerfiles (o el codigo del
#      mock de CAS): el codigo del backend y del frontend llega por bind
#      mount, y reconstruir de mas recrea los contenedores sin necesidad.
#   3. Renueva el node_modules del frontend si quedo viejo (vive en un volumen
#      anonimo que sobrevive al rebuild de la imagen).
#   4. Espera a que backend y frontend respondan y aplica las migraciones
#      (el backend no migra solo).
#
# Uso:
#   scripts/dev/up.sh            # levanta y vuelve a la terminal
#   scripts/dev/up.sh -f         # ademas sigue los logs (Ctrl+C no baja el stack)
#   scripts/dev/up.sh --build    # fuerza la reconstruccion de las imagenes
#
# Para bajarlo: docker compose down (conserva los datos de Postgres).
set -euo pipefail

cd "$(dirname "$0")/../.."

follow_logs=false
force_build=false
for arg in "$@"; do
  case "$arg" in
    -f | --logs) follow_logs=true ;;
    --build) force_build=true ;;
    -h | --help)
      sed -n '2,23p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "Opcion desconocida: $arg (ver $0 --help)" >&2
      exit 2
      ;;
  esac
done

step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[33m%s\033[0m\n' "$*" >&2; }
die() {
  printf '\033[31m%s\033[0m\n' "$*" >&2
  exit 1
}

docker compose version >/dev/null 2>&1 ||
  die "No encuentro 'docker compose' (v2). Ver el troubleshooting del README."

# --- 1. Archivos .env ---------------------------------------------------------
step "Revisando los .env"
for env_file in .env apps/backend/.env apps/frontend/.env; do
  example="${env_file}.example"
  [ -f "$example" ] || continue
  if [ ! -f "$env_file" ]; then
    cp "$example" "$env_file"
    echo "  $env_file creado desde $example"
    continue
  fi
  missing=$(comm -23 \
    <(grep -oE '^[A-Z_][A-Z0-9_]*=' "$example" | sort -u) \
    <(grep -oE '^[A-Z_][A-Z0-9_]*=' "$env_file" | sort -u))
  if [ -n "$missing" ]; then
    printf '\n# Agregadas por scripts/dev/up.sh desde %s\n' "$example" >>"$env_file"
    for key in $missing; do
      grep -m1 "^${key}" "$example" >>"$env_file"
      echo "  $env_file: agregada ${key%=} (valor de ejemplo)"
    done
  fi
done

# Puertos publicados (mismos defaults que docker-compose.yml).
set -a
# shellcheck disable=SC1091
. ./.env
set +a
frontend_url="http://localhost:${FRONTEND_PORT:-5173}"
backend_url="http://localhost:${BACKEND_PORT:-8000}"
cas_url="http://localhost:${CAS_MOCK_PORT:-8081}"

# --- 2. Contenedores ----------------------------------------------------------
# Huella de lo que entra en las imagenes y no llega por bind mount. Se guarda
# dentro de .git para que nunca se versione.
build_inputs() {
  sha256sum \
    infra/docker/backend.Dockerfile infra/docker/frontend.Dockerfile \
    apps/backend/pyproject.toml apps/backend/requirements.lock \
    apps/frontend/package.json apps/frontend/package-lock.json
  find infra/cas-mock -type f -not -path '*/__pycache__/*' -not -path '*/.*cache/*' \
    -print0 | sort -z | xargs -0 sha256sum
}
stamp="$(git rev-parse --git-dir)/sse-dev-up.stamp"
fingerprint=$(build_inputs | sha256sum | cut -d' ' -f1)

if $force_build || [ "$(cat "$stamp" 2>/dev/null)" != "$fingerprint" ]; then
  step "Construyendo las imagenes y levantando los contenedores"
  docker compose up -d --build
  echo "$fingerprint" >"$stamp"
else
  step "Levantando los contenedores (imagenes al dia)"
  docker compose up -d
fi

# --- 3. node_modules del frontend --------------------------------------------
# `npm ls` falla si falta o no coincide alguna dependencia de package.json.
if ! docker compose exec -T frontend npm ls --depth=0 >/dev/null 2>&1; then
  step "Renovando el node_modules del frontend (cambiaron las dependencias)"
  docker compose up -d --no-deps -V frontend
fi

# --- 4. Espera y migraciones --------------------------------------------------
wait_for() { # nombre, url, segundos
  local name=$1 url=$2 timeout=$3 i
  for ((i = 0; i < timeout; i += 2)); do
    curl -fsS -o /dev/null "$url" 2>/dev/null && return 0
    sleep 2
  done
  die "$name no respondio en ${timeout}s. Mirar: docker compose logs $name"
}

step "Esperando al backend"
wait_for backend "$backend_url/health" 120

step "Aplicando migraciones"
docker compose exec -T backend alembic upgrade head 2>&1 |
  grep -E 'Running upgrade|ERROR|Error' || echo "  La base ya estaba al dia."

step "Esperando al frontend"
wait_for frontend "$frontend_url/" 120

# --- Listo --------------------------------------------------------------------
sermo=$(docker compose exec -T mqtt mosquitto_sub -t "${MQTT_TOPIC_SERMO:-ra0/sermo}" -C 1 -W 2 2>/dev/null || true)
idle=$(grep -m1 '^SESSION_IDLE_MINUTES=' apps/backend/.env | cut -d= -f2 || true)

step "Stack levantado"
docker compose ps --format 'table {{.Service}}\t{{.Status}}'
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
  docker compose logs -f --tail=20
fi
