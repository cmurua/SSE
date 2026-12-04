#!/usr/bin/env bash
# Verifica el despliegue de prueba contra los criterios de aceptacion de la
# tarea 1.14 (ver infra/nginx/README.md).
#
#   scripts/deploy/check_deploy.sh <dominio>
#
# Desde cualquier maquina, verifica:
#   1. https://<dominio>/ sirve el SSE con un certificado valido;
#   2. http:// redirige a https://;
#   3. /api/v1/auth/login redirige al /login del Autenticador con la service
#      URL del SSE;
#   4. el header HSTS.
# Corrido en el servidor (con .env.deploy y el stack levantado), verifica
# ademas:
#   5. que el backend alcanza https://autenticar.unc.edu.ar.
#
# CHECK_CACERT=<archivo.pem> confia en ese certificado ademas de los del
# sistema. Sirve solo para probar en local con uno autofirmado: el criterio de
# aceptacion pide un certificado valido sin eso.
set -uo pipefail

DOMAIN="${1:?uso: $0 <dominio>}"
# Lo mismo que SSE_DOMAIN: solo el host. Con esquema, puerto o barra, las URL
# esperadas saldrian mal armadas y todo fallaria por otra razon.
if [[ ! "$DOMAIN" =~ ^[A-Za-z0-9.-]+$ ]]; then
  echo "dominio invalido: '$DOMAIN' (solo el host, sin https:// ni barra)" >&2
  exit 2
fi
CAS_URL="https://autenticar.unc.edu.ar"

CURL=(curl --silent --show-error --max-time 15 --output /dev/null)
CURL_HEAD=(curl --silent --max-time 15 --head)
if [[ -n "${CHECK_CACERT:-}" ]]; then
  # Absoluta antes del cd de abajo.
  CHECK_CACERT=$(realpath "$CHECK_CACERT") || exit 2
  CURL+=(--cacert "$CHECK_CACERT")
  CURL_HEAD+=(--cacert "$CHECK_CACERT")
fi

# La raiz del repo, donde estan docker-compose.deploy.yml y .env.deploy.
cd "$(dirname "$0")/../.." || exit 2
COMPOSE=(docker compose -f docker-compose.deploy.yml --env-file .env.deploy)

failures=0
ok() { printf '  OK    %s\n' "$1"; }
fail() { printf '  FALLA %s\n' "$1"; failures=$((failures + 1)); }

echo "1. Certificado y SPA en https://$DOMAIN/"
if status=$("${CURL[@]}" --write-out '%{http_code}' "https://$DOMAIN/"); then
  if [[ "$status" == 200 ]]; then
    ok "200 con certificado valido"
  else
    fail "respondio $status"
  fi
else
  fail "no se pudo conectar o el certificado no es valido (ver el error de curl)"
fi

echo "2. Redireccion de http:// a https://"
location=$("${CURL[@]}" --write-out '%{redirect_url}' "http://$DOMAIN/realtime") || location=""
if [[ "$location" == "https://$DOMAIN/realtime" ]]; then
  ok "-> $location"
else
  fail "se esperaba https://$DOMAIN/realtime y llego '${location}'"
fi

echo "3. /api/v1/auth/login redirige al Autenticador"
service="https%3A%2F%2F${DOMAIN}%2Fapi%2Fv1%2Fauth%2Fvalidate"
expected="$CAS_URL/login?service=$service"
if result=$("${CURL[@]}" --write-out '%{http_code} %{redirect_url}' "https://$DOMAIN/api/v1/auth/login"); then
  if [[ "$result" == "302 $expected" ]]; then
    ok "-> $expected"
  else
    fail "se esperaba '302 $expected' y llego '$result'"
  fi
else
  fail "no se pudo pedir /api/v1/auth/login"
fi

echo "4. HSTS"
if headers=$("${CURL_HEAD[@]}" "https://$DOMAIN/") \
  && hsts=$(grep -i '^strict-transport-security:' <<<"$headers"); then
  # max-age=0 es lo esperado solo en local (SSE_HSTS_MAX_AGE=0).
  ok "$(tr -d '\r' <<<"$hsts")"
else
  fail "falta el header Strict-Transport-Security"
fi

echo "5. El backend alcanza $CAS_URL"
if [[ -f .env.deploy ]]; then
  # Cualquier respuesta HTTP sirve: lo que se prueba es DNS, ruta, firewall y
  # la cadena del certificado de CAS desde el contenedor.
  if out=$("${COMPOSE[@]}" exec -T backend python -c "
import httpx
r = httpx.get('$CAS_URL/login', timeout=10)
print(r.status_code)
" 2>&1); then
    ok "respondio $(tail -n 1 <<<"$out")"
  else
    fail "$(tail -n 1 <<<"$out")"
  fi
else
  echo "  --    se omite: no hay .env.deploy (correrlo en el servidor)"
fi

echo
if ((failures)); then
  echo "$failures verificacion(es) fallaron."
  exit 1
fi
echo "Todo OK. Falta a mano: que $CAS_URL alcance https://$DOMAIN/api/v1/auth/validate (Single Logout)."
