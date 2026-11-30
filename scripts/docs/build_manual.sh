#!/usr/bin/env bash
# Genera el manual de usuario en PDF (RF07, tarea 6.6) a partir del mismo
# contenido que la pantalla de Ayuda: apps/frontend/src/content/help/es/*.md,
# en el orden de las pestanas (HELP_SECTIONS en helpContent.ts).
#
# Uso, desde cualquier carpeta del repo:
#   scripts/docs/build_manual.sh
#
# Corre pandoc en un contenedor (infra/docker/manual.Dockerfile), asi que solo
# hace falta Docker. Deja el PDF en
# apps/frontend/public/manual/manual-usuario-sse.pdf, que la pantalla de Ayuda
# ofrece para descargar. Cuando volver a generarlo: docs/manual-usuario/README.md.
set -euo pipefail

ROOT="$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
IMAGE="sse-manual"
HELP_DIR="apps/frontend/src/content/help/es"
HELP_CONTENT_TS="apps/frontend/src/features/help/services/helpContent.ts"
OUTPUT="apps/frontend/public/manual/manual-usuario-sse.pdf"

# Las secciones salen de helpContent.ts para que el PDF siga siempre el orden
# de la pantalla. Si se agrega una seccion alla, entra sola en el PDF.
mapfile -t SECTIONS < <(
  grep -o 'HELP_SECTIONS = \[[^]]*\]' "$ROOT/$HELP_CONTENT_TS" | grep -o '"[^"]*"' | tr -d '"'
)
if [ "${#SECTIONS[@]}" -eq 0 ]; then
  echo "No se encontro HELP_SECTIONS en $HELP_CONTENT_TS" >&2
  exit 1
fi

FILES=()
for section in "${SECTIONS[@]}"; do
  if [ ! -f "$ROOT/$HELP_DIR/$section.md" ]; then
    echo "Falta $HELP_DIR/$section.md" >&2
    exit 1
  fi
  FILES+=("$section.md")
done

# Fecha de version: la del ultimo commit que toco el contenido, para que
# regenerar sin cambios de por medio de el mismo PDF.
VERSION_DATE="$(git -C "$ROOT" log -1 --format=%cs -- "$HELP_DIR" "${HELP_DIR%/es}/img")"
VERSION_DATE="${VERSION_DATE:-$(date +%F)}"

mkdir -p "$ROOT/$(dirname "$OUTPUT")"

docker build --quiet --tag "$IMAGE" --file "$ROOT/infra/docker/manual.Dockerfile" "$ROOT/infra/docker" >/dev/null

# header-includes ensancha el numero de seccion en el indice (4.10, 4.11...).
# Se trabaja desde la carpeta del idioma: las imagenes se escriben como
# ../img/<archivo>, relativas al .md (ver docs/manual-usuario/README.md).
docker run --rm \
  --user "$(id -u):$(id -g)" \
  --volume "$ROOT:/data" \
  --workdir "/data/$HELP_DIR" \
  --env HOME=/tmp \
  "$IMAGE" \
  "${FILES[@]}" \
  --from markdown \
  --pdf-engine xelatex \
  --top-level-division chapter \
  --toc --toc-depth 2 \
  --number-sections \
  --metadata title="Manual de usuario" \
  --metadata subtitle="SSE · Sistema de Soporte a la Enseñanza · Reactor Nuclear RA-0" \
  --metadata author="Universidad Nacional de Córdoba · FCEFyN" \
  --metadata date="Versión del $VERSION_DATE" \
  --metadata lang=es-AR \
  --metadata toc-title="Índice" \
  --variable documentclass=report \
  --variable papersize=a4 \
  --variable geometry:margin=2.5cm \
  --variable colorlinks=true \
  --variable mainfont="DejaVu Serif" \
  --variable sansfont="DejaVu Sans" \
  --variable monofont="DejaVu Sans Mono" \
  --variable header-includes='\makeatletter\renewcommand*\l@section{\@dottedtocline{1}{1.5em}{2.8em}}\makeatother' \
  --output "/data/$OUTPUT"

echo "Manual generado: $OUTPUT ($VERSION_DATE)"
