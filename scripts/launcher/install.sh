#!/usr/bin/env bash
# Instala el acceso directo del lanzador del SSE para el usuario actual, sin
# sudo: el SSE aparece en el menu de aplicaciones y se abre con un clic, sin
# terminal. Ver docs/decisions/0009-lanzador-del-sse.md.
#
#   scripts/launcher/install.sh                # menu de aplicaciones
#   scripts/launcher/install.sh --escritorio   # ademas, en el Escritorio
#   scripts/launcher/install.sh --desinstalar  # quita el acceso directo y el icono
#
# Antes de instalar revisa los requisitos y, si falta algo, dice el comando
# exacto para resolverlo. Sin Python 3.10 o tkinter no instala: la ventana no
# podria abrirse. Sin Docker, Compose v2 o el grupo docker instala igual y
# avisa: la ventana se abre y lo explica.
#
# Es idempotente: volver a correrlo regenera el acceso directo con la ruta
# actual del repo (tambien el del Escritorio, si ya estaba) y con el Python
# que encuentra ahora. Nunca toca el stack ni sus datos.
set -euo pipefail
# Bash 5.2: que "&" en el reemplazo de ${var//patron/reemplazo} sea literal.
shopt -u patsub_replacement 2>/dev/null || true

readonly APP_ID="sse-ra0"
readonly APP_NAME="SSE RA-0"
readonly MARKER="# Generado por scripts/launcher/install.sh"
readonly MIN_MAJOR=3 MIN_MINOR=10

usage() {
  cat <<'EOF'
Uso: scripts/launcher/install.sh [--escritorio | --desinstalar]

Instala el acceso directo del lanzador del SSE en el menú de aplicaciones.

  --escritorio   además, pone el acceso directo en el Escritorio
  --desinstalar  quita el acceso directo y el ícono (no toca el SSE ni sus datos)
  -h, --help     muestra esta ayuda
EOF
}

say() { printf '%s\n' "$@"; }
err() {
  printf 'install.sh: %s\n' "$1" >&2
  shift
  if [ $# -gt 0 ]; then
    printf '  %s\n' "$@" >&2
  fi
}

on_desktop=false
uninstall=false
for arg in "$@"; do
  case "$arg" in
    --escritorio) on_desktop=true ;;
    --desinstalar) uninstall=true ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      err "opción desconocida: $arg"
      usage >&2
      exit 2
      ;;
  esac
done
if $on_desktop && $uninstall; then
  err "--escritorio y --desinstalar no van juntos."
  exit 2
fi

if [ "$EUID" -eq 0 ]; then
  err "no lo corra con sudo: el acceso directo se instala para su usuario," \
    "en su carpeta personal. Córralo como su usuario."
  exit 1
fi
if [ -z "${HOME:-}" ]; then
  err "falta la variable HOME."
  exit 1
fi

launcher_dir=$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")
readonly launcher_dir
readonly launcher="$launcher_dir/sse-launcher"
readonly template="$launcher_dir/$APP_ID.desktop.in"
readonly icon_source="$launcher_dir/icon.svg"

# XDG Base Directory: una ruta relativa en XDG_DATA_HOME no vale.
data_home="${XDG_DATA_HOME:-}"
case "$data_home" in
  /*) ;;
  *) data_home="$HOME/.local/share" ;;
esac
readonly data_home
readonly apps_dir="$data_home/applications"
readonly entry="$apps_dir/$APP_ID.desktop"
readonly icon_theme_dir="$data_home/icons/hicolor"
readonly icon="$icon_theme_dir/scalable/apps/$APP_ID.svg"

# Carpeta del Escritorio, o vacio si el usuario no tiene una.
desktop_dir() {
  local dir=""
  if command -v xdg-user-dir >/dev/null 2>&1; then
    dir=$(xdg-user-dir DESKTOP 2>/dev/null || true)
  fi
  if [ -z "$dir" ]; then
    dir="$HOME/Desktop"
  fi
  # XDG_DESKTOP_DIR="$HOME" es la forma de decir "sin Escritorio".
  if [ "${dir%/}" = "${HOME%/}" ]; then
    dir=""
  fi
  printf '%s\n' "$dir"
}

# Si el archivo lo genero este instalador (lleva la marca en la primera linea).
is_ours() {
  local first=""
  [ -f "$1" ] || return 1
  IFS= read -r first <"$1" || true
  [[ "$first" == "$MARKER"* ]]
}

# GNOME no siempre ve un icono nuevo si la carpeta tiene un cache viejo.
refresh_icon_cache() {
  if [ -f "$icon_theme_dir/icon-theme.cache" ] &&
    command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache --force --ignore-theme-index --quiet "$icon_theme_dir" ||
      true
  fi
}

# Un argumento del Exec de un .desktop, entre comillas. Primero las reglas de
# las comillas del Exec y despues las de un valor de tipo string (que duplican
# las barras); "%" es un codigo de campo y va doble.
exec_arg() {
  local s=$1
  s=${s//\\/\\\\}
  s=${s//\"/\\\"}
  s=${s//\`/\\\`}
  s=${s//\$/\\\$}
  s=${s//\\/\\\\}
  s=${s//\%/%%}
  printf '"%s"' "$s"
}

remove_ours() {
  if is_ours "$1"; then
    rm -f -- "$1"
    say "  Quitado: $1"
  elif [ -e "$1" ]; then
    say "  No se quitó $1: no lo creó este instalador."
  fi
}

if $uninstall; then
  say "Quitando el acceso directo del SSE..."
  remove_ours "$entry"
  desktop=$(desktop_dir)
  if [ -n "$desktop" ]; then
    remove_ours "$desktop/$APP_ID.desktop"
  fi
  if [ -f "$icon" ]; then
    rm -f -- "$icon"
    say "  Quitado: $icon"
    refresh_icon_cache
  fi
  say "" "Listo. El SSE y sus datos quedan como estaban: si está levantado," \
    "se baja con \`python3 -m sse_launcher down\` desde scripts/launcher."
  exit 0
fi

for file in "$launcher" "$template" "$icon_source"; do
  if [ ! -f "$file" ]; then
    err "falta $file. Vuelva a descargar la copia del SSE."
    exit 1
  fi
done

# --- Requisitos -------------------------------------------------------------

blocking=0
warnings=0
ok() { printf '  ✓ %s\n' "$1"; }
problem() {
  printf '  ✗ %s\n' "$1"
  shift
  printf '      %s\n' "$@"
}

user=$(id -un 2>/dev/null || printf '%s' "${USER:-\$USER}")

say "Revisando los requisitos del lanzador del SSE..."

python=$(command -v python3 2>/dev/null || true)
case "$python" in
  /*) ;;
  *) python="" ;;
esac
if [ -z "$python" ]; then
  problem "Python 3" \
    "Falta Python 3. Instálelo con:" \
    "  sudo apt install python3 python3-tk"
  blocking=1
else
  version=$("$python" -c 'import sys; print("%d.%d" % sys.version_info[:2])' \
    2>/dev/null || true)
  major=${version%%.*}
  minor=${version#*.}
  if ! [[ "$major" =~ ^[0-9]+$ && "$minor" =~ ^[0-9]+$ ]]; then
    problem "Python 3.$MIN_MINOR o más" \
      "No se pudo averiguar la versión de $python. Instale Python con:" \
      "  sudo apt install python3 python3-tk"
    blocking=1
  elif ((major < MIN_MAJOR || (major == MIN_MAJOR && minor < MIN_MINOR))); then
    problem "Python 3.$MIN_MINOR o más" \
      "Este Python es el $version ($python). El lanzador necesita 3.$MIN_MINOR o más," \
      "que trae Ubuntu desde la 22.04: actualice el sistema o instale un Python" \
      "más nuevo y vuelva a correr este instalador."
    blocking=1
  else
    ok "Python $version ($python)"
    if "$python" -c 'import tkinter' >/dev/null 2>&1; then
      ok "tkinter (dibuja la ventana)"
    else
      problem "tkinter (dibuja la ventana)" \
        "Falta tkinter, la parte de Python que dibuja ventanas. Instálelo con:" \
        "  sudo apt install python3-tk"
      blocking=1
    fi
  fi
fi

if ! command -v docker >/dev/null 2>&1; then
  problem "Docker" \
    "Docker no está instalado. En Ubuntu, instálelo y dele permiso a su usuario con:" \
    "  sudo apt install docker.io docker-compose-v2" \
    "  sudo usermod -aG docker $user" \
    "Después cierre la sesión y vuelva a entrar. En otras distribuciones:" \
    "https://docs.docker.com/engine/install/"
  warnings=1
else
  ok "Docker"
  compose=$(docker compose version --short 2>/dev/null || true)
  compose_major=${compose#v}
  compose_major=${compose_major%%.*}
  if [[ "$compose_major" =~ ^[0-9]+$ ]] && ((compose_major >= 2)); then
    ok "Docker Compose v2 ($compose)"
  else
    problem "Docker Compose v2" \
      "Falta Docker Compose v2 (el comando \`docker compose\`). En Ubuntu, instálelo con:" \
      "  sudo apt install docker-compose-v2" \
      "(docker-compose-plugin si instaló Docker desde el repositorio de Docker)."
    warnings=1
  fi

  # Solo Docker Engine usa el grupo docker; Docker Desktop no lo crea.
  if ! getent group docker >/dev/null 2>&1; then
    ok "Permiso para usar Docker (sin grupo docker: no hace falta)"
  elif [[ " $(id -nG 2>/dev/null) " == *" docker "* ]]; then
    ok "Permiso para usar Docker (grupo docker)"
  elif [[ " $(id -nG "$user" 2>/dev/null) " == *" docker "* ]]; then
    problem "Permiso para usar Docker" \
      "Su usuario ya está en el grupo docker, pero el cambio se aplica recién" \
      "al cerrar la sesión y volver a entrar."
    warnings=1
  else
    problem "Permiso para usar Docker" \
      "Su usuario no está en el grupo docker. Quien administre la máquina tiene" \
      "que agregarlo con:" \
      "  sudo usermod -aG docker $user" \
      "Después cierre la sesión y vuelva a entrar. Ojo: el grupo docker da" \
      "permisos equivalentes a los de administrador."
    warnings=1
  fi
fi

if ((blocking)); then
  say "" "No se instaló el acceso directo: sin lo marcado con ✗ la ventana del" \
    "lanzador no puede abrirse. Resuélvalo y vuelva a correr scripts/launcher/install.sh."
  exit 1
fi

# --- Acceso directo e icono -------------------------------------------------

for path in "$python" "$launcher"; do
  if [[ "$path" == *[[:cntrl:]]* ]]; then
    err "la ruta $(printf '%q' "$path") tiene caracteres de control:" \
      "muévala a una carpeta con un nombre común y vuelva a correr el instalador."
    exit 1
  fi
done
exec_line="Exec=$(exec_arg "$python") $(exec_arg "$launcher")"

if [ -e "$entry" ] && ! is_ours "$entry"; then
  err "ya hay un $entry que no creó este instalador." \
    "Bórrelo o renómbrelo y vuelva a correr scripts/launcher/install.sh."
  exit 1
fi

mkdir -p -- "$apps_dir" "$(dirname -- "$icon")"

# Se escribe al lado y se renombra: el menu nunca ve un archivo a medias.
tmp="$entry.tmp.$$"
trap 'rm -f -- "$tmp"' EXIT
while IFS= read -r line || [ -n "$line" ]; do
  if [ "$line" = "Exec=@EXEC@" ]; then
    printf '%s\n' "$exec_line"
  else
    printf '%s\n' "$line"
  fi
done <"$template" >"$tmp"
chmod 644 -- "$tmp"
mv -f -- "$tmp" "$entry"

cp -f -- "$icon_source" "$icon"
chmod 644 -- "$icon"
refresh_icon_cache

say "" "Listo: \"$APP_NAME\" está en el menú de aplicaciones."
say "  Acceso directo: $entry" "  Ícono: $icon"

# Escritorio: con --escritorio, o si ya estaba (para actualizar la ruta).
desktop=$(desktop_dir)
desktop_entry=""
if [ -n "$desktop" ]; then
  desktop_entry="$desktop/$APP_ID.desktop"
fi
if $on_desktop || is_ours "$desktop_entry"; then
  if [ -z "$desktop" ]; then
    say "" "No se puso en el Escritorio: su usuario no tiene una carpeta de Escritorio."
  elif [ ! -d "$desktop" ]; then
    say "" "No se puso en el Escritorio: no existe la carpeta $desktop."
  elif [ -e "$desktop_entry" ] && ! is_ours "$desktop_entry"; then
    say "" "No se puso en el Escritorio: ya hay un $desktop_entry que no creó este" \
      "instalador. Bórrelo o renómbrelo y vuelva a correr con --escritorio."
  else
    cp -f -- "$entry" "$desktop_entry"
    # GNOME abre un .desktop del Escritorio solo si es ejecutable y confiable.
    chmod 755 -- "$desktop_entry"
    say "  En el Escritorio: $desktop_entry"
    if ! command -v gio >/dev/null 2>&1 ||
      ! gio set "$desktop_entry" metadata::trusted true >/dev/null 2>&1; then
      say "  No se pudo marcar como confiable. Si el Escritorio no lo abre, haga clic" \
        "  derecho sobre el ícono y elija \"Permitir lanzar\"."
    fi
  fi
fi

if ((warnings)); then
  say "" "El lanzador se abre, pero lo marcado con ✗ hay que resolverlo para" \
    "levantar el SSE. La ventana también lo explica."
fi
